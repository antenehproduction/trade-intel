"""Data hub, map side: find a parcel's lot lines, ask each public layer what touches the lot, measure it.

Every answer is cached in data/hub/cache/<layer>/<pin>.json for 90 days (SOP 6), so a re-run costs nothing
and the hub stays polite to city servers. Distances and areas use a local flat projection around the lot,
accurate to well under 1% at lot scale.
"""
import glob, json, math, os, time
import requests
from shapely.geometry import Polygon, MultiPolygon, LineString, MultiLineString, Point, shape
from shapely.ops import unary_union
from shapely import clip_by_rect

from .config import DATA, HUB, UA, LAYERS, DEM

CACHE_DAYS = 90
M2FT, M2SF = 3.28084, 10.7639


# ---------- parcels ----------
# pin_index.txt: one fixed-width line per PIN, sorted, "PIN FILE ROW". Looked up by binary search on disk,
# so finding a lot never loads the 700,000-row county list into memory.
_W = 30


def _pin_index():
    path = os.path.join(HUB, "pin_index.txt")
    if os.path.exists(path): return path
    os.makedirs(HUB, exist_ok=True)
    rows = []
    for f in sorted(glob.glob(os.path.join(DATA, "kc", "county_parcels", "*.json"))):
        for i, r in enumerate(json.load(open(f))): rows.append(f"{r[0]:<10} {os.path.basename(f):<12} {i:<5}\n")
    rows.sort()
    with open(path, "w", newline="") as fh: fh.writelines(rows)
    return path


def _locate(pin):
    path = _pin_index(); n = os.path.getsize(path) // _W
    with open(path, "rb") as fh:
        lo, hi = 0, n
        while lo < hi:
            mid = (lo + hi) // 2; fh.seek(mid * _W); line = fh.read(_W).decode()
            if line[:10] < pin: lo = mid + 1
            else: hi = mid
        if lo < n:
            fh.seek(lo * _W); row = index_row(fh.read(_W).decode())
            if row[0] == pin: return row[1], row[2]
    return None


def index_row(line):
    """(pin, file, row) from one fixed-width index line; a few county PINs contain spaces, so slice rather than split"""
    return line[:10], line[11:23].strip(), int(line[24:29])


def parcel(pin):
    """{pin, addr, zip, city, ring [[lng, lat] ...]} from the King County parcel download"""
    hit = _locate(pin)
    if not hit: raise KeyError(f"PIN {pin} is not in data/kc/county_parcels")
    r = json.load(open(os.path.join(DATA, "kc", "county_parcels", hit[0])))[hit[1]]
    # parcels with no street address carry the city in capitals ("SEATTLE"); the layer registry is keyed "Seattle"
    return dict(pin=r[0], addr=r[1], zip=r[2], city=(r[3] or "").title(), ring=r[4])


class Frame:
    """local metres around a lot"""
    def __init__(self, ring):
        self.lng0 = sum(p[0] for p in ring) / len(ring); self.lat0 = sum(p[1] for p in ring) / len(ring)
        self.kx = math.cos(math.radians(self.lat0)) * 111_320.0; self.ky = 110_540.0

    def xy(self, lng, lat): return ((lng - self.lng0) * self.kx, (lat - self.lat0) * self.ky)

    def ll(self, x, y): return (x / self.kx + self.lng0, y / self.ky + self.lat0)

    def geom(self, g, small_rings=False, clip=None):
        """ArcGIS JSON geometry (WGS84) -> shapely in local metres. With clip (minx, miny, maxx, maxy in metres), only the
        part inside that box is built: a region-sized polygon with hundreds of holes costs no more than a small one."""
        if g is None: return None
        if "x" in g: return Point(self.xy(g["x"], g["y"]))
        if "paths" in g: return MultiLineString([[self.xy(*p[:2]) for p in path] for path in g["paths"] if len(path) > 1])
        if "rings" in g:
            outers, holes = [], []
            for ring in g["rings"]:
                if len(ring) < 4: continue
                pts = [self.xy(*p[:2]) for p in ring]
                if clip:
                    xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
                    far = max(xs) < clip[0] or min(xs) > clip[2] or max(ys) < clip[1] or min(ys) > clip[3]
                poly = Polygon(pts)
                if not poly.is_valid: poly = poly.buffer(0)
                # ArcGIS: outer rings run clockwise; sum of (x2 - x1)(y2 + y1) > 0 means clockwise
                if small_rings:   # layer drawn as a region-wide mask: the small rings are the areas
                    if poly.area <= 25e6 and not (clip and far): outers.append(poly)
                    continue
                signed = sum((ring[k + 1][0] - ring[k][0]) * (ring[k + 1][1] + ring[k][1]) for k in range(len(ring) - 1))
                if clip and far: continue
                if clip: poly = clip_by_rect(poly, *clip)
                (outers if signed > 0 else holes).append(poly)
            if not outers: outers, holes = holes, []
            g2 = unary_union(outers)
            if holes: g2 = g2.difference(unary_union(holes))
            return g2
        return None


def lot_polygon(p):
    fr = Frame(p["ring"]); poly = Polygon([fr.xy(*q) for q in p["ring"]])
    return fr, (poly if poly.is_valid else poly.buffer(0))


# ---------- one layer query ----------
def query(layer, p, near_m=None, geometry=True):
    """features of `layer` touching the lot (or within near_m metres), cached; returns list of {attrs, geometry}"""
    near_m = layer["near_m"] if near_m is None else near_m
    path = os.path.join(HUB, "cache", layer["key"], f"{p['pin']}_{near_m}{'' if geometry else '_attrs'}.json")
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < CACHE_DAYS * 86400:
        return json.load(open(path))
    g = {"rings": [p["ring"]], "spatialReference": {"wkid": 4326}}
    params = {"f": "json", "geometry": json.dumps(g), "geometryType": "esriGeometryPolygon", "inSR": 4326, "outSR": 4326,
              "spatialRel": "esriSpatialRelIntersects", "outFields": layer["fields"] or "OBJECTID", "returnGeometry": "true" if geometry else "false"}
    if near_m: params.update(distance=near_m, units="esriSRUnit_Meter")
    for attempt in range(3):
        try:
            r = requests.post(layer["url"] + "/query", data=params, headers=UA, timeout=90)
            d = r.json()
            if "error" in d: raise RuntimeError(str(d["error"])[:200])
            break
        except Exception as e:
            if attempt == 2: return {"error": str(e)[:200]}
            time.sleep(3 * (attempt + 1))
    allow = [f for f in (layer["fields"] or "").split(",") if f]
    feats = [{"a": {k: v for k, v in (f.get("attributes") or {}).items() if k in allow}, "g": f.get("geometry")} for f in d.get("features", [])]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(feats, open(path, "w"))
    time.sleep(0.25)   # polite pause between calls
    return feats


def measure(layer, p):
    """the layer's answer for this lot, in plain numbers"""
    if layer["kind"] == "zone":
        # zones tile the map, so one zone touching the lot covers all of it: no outlines needed (FEMA's zone X outline is megabytes)
        attrs = query(layer, p, geometry=False)
        if isinstance(attrs, list) and len(attrs) <= 1:
            items = [dict(share=1.0, **attrs[0]["a"])] if attrs else []
            return dict(key=layer["key"], group=layer["group"], label=layer["label"], n=len(attrs), hit=bool(items), share=1.0 if items else 0, items=items)
    feats = query(layer, p)
    if isinstance(feats, dict): return dict(key=layer["key"], label=layer["label"], error=feats["error"])
    fr, lot = lot_polygon(p)
    out = dict(key=layer["key"], group=layer["group"], label=layer["label"], n=len(feats))
    if layer["kind"] in ("zone", "area"):
        parts = []
        box = lot.buffer(5).bounds
        for f in feats:
            g = fr.geom(f["g"], layer.get("small_rings"), clip=box)
            if g is None or g.is_empty: continue
            share = g.intersection(lot).area / lot.area if lot.area else 0
            if share > 0.001: parts.append(dict(share=round(share, 3), **f["a"]))
        parts.sort(key=lambda x: -x["share"])
        out.update(hit=bool(parts), share=round(min(1, sum(x["share"] for x in parts)), 3), items=parts[:6])
    elif layer["kind"] == "near":
        items = []
        for f in feats:
            g = fr.geom(f["g"])
            if g is None or g.is_empty: continue
            items.append(dict(ft=round(g.distance(lot) * M2FT), **f["a"]))
        items.sort(key=lambda x: x["ft"])
        out.update(hit=bool(items), nearest_ft=items[0]["ft"] if items else None, items=items[:8])
    elif layer["kind"] == "crowns":
        trees = []
        for f in feats:
            g = fr.geom(f["g"])
            if g is None or g.is_empty: continue
            inside = lot.contains(g.centroid)
            h = (f["a"].get("Hgt_Q98") or 0) * M2FT; spread = 2 * (f["a"].get("Radius") or 0) * M2FT
            trees.append(dict(inside=inside, height_ft=round(h), spread_ft=round(spread), type=f["a"].get("Type"),
                              over_lot=round(g.intersection(lot).area / max(g.area, 1), 2)))
        on = [t for t in trees if t["inside"]]
        big = [t for t in on if t["height_ft"] >= 50 or t["spread_ft"] >= 40]
        canopy = unary_union([fr.geom(f["g"]) for f in feats if fr.geom(f["g"]) is not None]).intersection(lot).area / lot.area if feats else 0
        out.update(hit=bool(on), trees_on_lot=len(on), large_on_lot=len(big), overhanging=len(trees) - len(on), canopy_share=round(canopy, 2),
                   items=sorted(on, key=lambda t: -t["height_ft"])[:8])
    return out


# ---------- slope from USGS 3DEP (1 m lidar where flown) ----------
def slope(p, step_m=4.0, max_pts=144):
    path = os.path.join(HUB, "cache", "dem", f"{p['pin']}.json")
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < CACHE_DAYS * 86400:
        return json.load(open(path))
    fr, lot = lot_polygon(p)
    x0, y0, x1, y1 = lot.bounds
    while ((x1 - x0) / step_m + 1) * ((y1 - y0) / step_m + 1) > max_pts: step_m *= 1.25
    grid = [(x0 + i * step_m, y0 + j * step_m) for i in range(int((x1 - x0) / step_m) + 1) for j in range(int((y1 - y0) / step_m) + 1)]
    grid = [q for q in grid if lot.buffer(1).contains(Point(q))]
    pts = [list(fr.ll(*q)) for q in grid]
    try:
        r = requests.get(DEM, params={"geometry": json.dumps({"points": pts, "spatialReference": {"wkid": 4326}}), "geometryType": "esriGeometryMultipoint",
                                      "returnFirstValueOnly": "true", "f": "json"}, headers=UA, timeout=90).json()
        z = {}
        for s in r.get("samples", []):
            try: z[(round(s["location"]["x"], 7), round(s["location"]["y"], 7))] = float(s["value"])
            except (TypeError, ValueError, KeyError): pass
        vals = []
        for q, ll in zip(grid, pts):
            v = z.get((round(ll[0], 7), round(ll[1], 7)))
            if v is not None: vals.append((q[0], q[1], v))
        if len(vals) < 4: return {"error": "too few elevation samples"}
        # least-squares plane z = a x + b y + c -> overall grade; largest neighbour-to-neighbour grade -> steepest pitch
        n = len(vals); sx = sum(v[0] for v in vals); sy = sum(v[1] for v in vals); sz = sum(v[2] for v in vals)
        sxx = sum(v[0] ** 2 for v in vals); syy = sum(v[1] ** 2 for v in vals); sxy = sum(v[0] * v[1] for v in vals)
        sxz = sum(v[0] * v[2] for v in vals); syz = sum(v[1] * v[2] for v in vals)
        import numpy as np
        a, b, c = np.linalg.lstsq(np.array([[sxx, sxy, sx], [sxy, syy, sy], [sx, sy, n]]), np.array([sxz, syz, sz]), rcond=None)[0]
        steep = 0
        for i, v in enumerate(vals):
            for w in vals[i + 1:]:
                d = math.hypot(v[0] - w[0], v[1] - w[1])
                if step_m * .9 <= d <= step_m * 1.5: steep = max(steep, abs(v[2] - w[2]) / d)
        zs = [v[2] for v in vals]
        out = dict(samples=n, relief_ft=round((max(zs) - min(zs)) * M2FT, 1), grade_pct=round(100 * math.hypot(a, b), 1),
                   steepest_pct=round(100 * steep, 1), falls_toward=["E", "NE", "N", "NW", "W", "SW", "S", "SE"][round((math.degrees(math.atan2(-b, -a)) % 360) / 45) % 8])
    except Exception as e:
        return {"error": str(e)[:200]}
    os.makedirs(os.path.dirname(path), exist_ok=True); json.dump(out, open(path, "w"))
    return out


def layers_for(city):
    return [l for l in LAYERS if l["city"] in ("*", city)]
