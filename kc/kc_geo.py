"""Lot outlines + terrain for every countywide new-home parcel (data/kc/kc_newbuild.csv).
Writes data/kc/kc_geo.json: {pin: {"c":[lng,lat], "r":[delta-encoded micro-degree ring], "sqft":lot area,
"slope":%, "relief":ft, "terrain":class}}. Resumable; checkpoints every batch. Run with cwd = kit dir."""
import json, math, os, sys, time
import numpy as np, pandas as pd, requests
from shapely.geometry import Polygon, Point

PARCELS = "https://gismaps.kingcounty.gov/arcgis/rest/services/Property/KingCo_Parcels/MapServer/0/query"
EPQS = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/getSamples"
OUT = "data/kc/kc_geo.json"
S = requests.Session(); S.headers["User-Agent"] = "TradeIntel research (public records)"
FT = 3.28084


def post(url, **p):
    for i in range(5):
        try:
            r = S.post(url, data=p, timeout=120); r.raise_for_status(); j = r.json()
            if "error" in j: raise RuntimeError(j["error"])
            return j
        except Exception as ex:
            if i == 4: raise
            time.sleep(3 * (i + 1))


def enc(coords):
    pts = [(round(x * 1e6), round(y * 1e6)) for x, y in coords]
    out = [pts[0][0], pts[0][1]]
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        if (bx, by) != (ax, ay): out += [bx - ax, by - ay]
    return out


geo = json.load(open(OUT)) if os.path.exists(OUT) else {}
pins = sorted(p for p in set(pd.read_csv("data/kc/kc_newbuild.csv", dtype={"pin": str}).pin) if "slope" not in geo.get(p, {}) and not geo.get(p, {}).get("done"))
print("parcels to fetch", len(pins), flush=True)
polys = {}
for i in range(0, len(pins), 250):
    chunk = pins[i:i + 250]
    j = post(PARCELS, where="PIN IN (%s)" % ",".join(f"'{p}'" for p in chunk), outFields="PIN", returnGeometry="true",
             outSR=4326, geometryPrecision=6, f="json")
    for f in j.get("features", []):
        rings = [r for r in (f.get("geometry") or {}).get("rings", []) if len(r) >= 4]
        if rings:
            polys[f["attributes"]["PIN"]] = Polygon(max(rings, key=lambda r: Polygon(r).area)).buffer(0)
    if i % 5000 == 0: print("  parcels", i, flush=True)
print("polygons", len(polys), flush=True)

# terrain: 5 samples per lot (center + 4 inner points), 20 lots per request, 6 requests in parallel
from concurrent.futures import ThreadPoolExecutor


def do_batch(batch):
    pts, owner = [], []
    for p, g in batch:
        c = g.representative_point(); minx, miny, maxx, maxy = g.bounds
        cand = [(c.x, c.y)] + [(c.x + (x - c.x) * .55, c.y + (y - c.y) * .55) for x, y in ((minx, miny), (maxx, miny), (maxx, maxy), (minx, maxy))]
        cand = [q for q in cand if g.contains(Point(q))] or [(c.x, c.y)]
        pts += cand; owner += [p] * len(cand)
    try:
        j = post(EPQS, geometry=json.dumps({"points": [[round(x, 7), round(y, 7)] for x, y in pts], "spatialReference": {"wkid": 4326}}),
                 geometryType="esriGeometryMultipoint", returnFirstValueOnly="true", f="json")
        val = {s["locationId"]: float(s["value"]) for s in j.get("samples", []) if s.get("value") not in (None, "NoData")}
    except Exception:
        val = {}
    res = {}
    for p, g in batch:
        idx = [k for k, o in enumerate(owner) if o == p and k in val]
        c = g.centroid
        KX, KY = 111320 * math.cos(math.radians(c.y)), 110574
        rec = {"c": [round(c.x, 6), round(c.y, 6)], "r": enc(list(g.simplify(0.000006).exterior.coords)),
               "sqft": round(g.area * KX * KY * FT * FT)}
        if len(idx) >= 3:
            A = np.array([[(pts[k][0] - c.x) * KX, (pts[k][1] - c.y) * KY, 1] for k in idx]); z = np.array([val[k] for k in idx])
            (gx, gy, _), *_ = np.linalg.lstsq(A, z, rcond=None)
            sl = math.hypot(gx, gy) * 100
            rec.update(slope=round(sl, 1), relief=round((z.max() - z.min()) * FT, 1),
                       terrain="Flat" if sl < 5 else "Gentle slope" if sl < 10 else "Moderate slope" if sl < 15 else "Steep (hillside)" if sl < 40 else "Very steep")
        res[p] = rec
    return res


items = [(p, g) for p, g in polys.items() if not g.is_empty]
batches = [items[i:i + 20] for i in range(0, len(items), 20)]
with ThreadPoolExecutor(6) as ex:
    for n, res in enumerate(ex.map(do_batch, batches)):
        geo.update(res)
        if n % 100 == 0:
            json.dump(geo, open(OUT, "w"), separators=(",", ":")); print("  terrain", n * 20, "/", len(items), flush=True)
json.dump(geo, open(OUT, "w"), separators=(",", ":"))
from collections import Counter
print("done", len(geo), Counter(v.get("terrain") for v in geo.values()).most_common(), flush=True)
