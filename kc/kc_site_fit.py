"""Site-fit facts for every parcel in a set of ZIPs: lot coverage, where the house sits, corner lot, alley, distance to
schools, bus stops and Link stations, and the county topography flag. Feeds the map's "Find properties" search.
  python kc/kc_osm_fetch.py [ZIP ...]     (building outlines + stops, OpenStreetMap)
  python kc/kc_site_fit.py [ZIP ...]      -> data/kc/county_out/s/fit.gz.txt, s/zips.json, s/meta.json
How each fact is made (all from public data):
- Lot lines: King County parcels (data/kc/county_parcels). Rights of way are the gaps between parcels.
- Frontage: each lot edge is probed outward. A gap of 8.5 m (28 ft) or less to the next parcel is an alley; 8.5 to 30 m
  is a street; further is open land (park, water, freeway). Corner lot: street frontage on two sides at 45 to 135 degrees.
- House: OpenStreetMap building outlines inside the lot (pieces under 15 m2 ignored). Coverage = building area / lot area.
  Without an outline, coverage falls back to the Assessor's first floor + attached garage (marked as an estimate).
- House position: the lot and buildings are measured along the main street frontage. Open strip to one side, in front
  (house at the back) or behind (house at the front), in feet.
- Schools: parcels whose present use is School (public or private); distance from lot line to school lot line.
- Transit: OpenStreetMap bus stops and Link light-rail stations; distance from the lot's centre.
- Topography: the Assessor's topography flag (slope or terrain problem), plus steep-slope and landslide flags."""
import base64, glob, gzip, json, math, os, sys
import numpy as np
import pandas as pd
import shapely
from shapely.geometry import Polygon, Point, LineString
from shapely.strtree import STRtree

ZIPS = sys.argv[1:] or "98155 98133 98177 98125 98117 98103 98105 98195 98112 98102 98109 98119 98199 98115".split()
Z = set(ZIPS)
SRC, OSM, OUT = "data/kc_assessor/csv/", "data/kc/osm/", "data/kc/county_out/s/"
os.makedirs(OUT, exist_ok=True)
LAT0 = 47.68; KX = math.cos(math.radians(LAT0)) * 111320.0; KY = 110540.0; LNG0 = -122.33
xy = lambda lng, lat: ((lng - LNG0) * KX, (lat - LAT0) * KY)
ll = lambda x, y: (x / KX + LNG0, y / KY + LAT0)
M2FT, M2SF = 3.28084, 10.7639

# ---------- parcels in and around the ZIPs ----------
rows = []
for f in sorted(glob.glob("data/kc/county_parcels/*.json")):
    rows += [r for r in json.load(open(f)) if r[4] and len(r[4]) >= 4]
inz = [r for r in rows if r[2] in Z]
xs = [p[0] for r in inz for p in r[4]]; ys = [p[1] for r in inz for p in r[4]]
bb = (min(xs) - .01, min(ys) - .007, max(xs) + .01, max(ys) + .007)
near = [r for r in rows if bb[0] <= r[4][0][0] <= bb[2] and bb[1] <= r[4][0][1] <= bb[3]]
del rows
print("parcels in ZIPs", len(inz), "with surroundings", len(near), flush=True)

# Assessor facts: present use, lot size, zoning, topography / hazard flags
pins = {r[0] for r in near}
fact = {}
for ch in pd.read_csv(SRC + "EXTR_Parcel.csv", dtype=str, encoding="latin-1", chunksize=200_000,
                      usecols=["Major", "Minor", "PresentUse", "SqFtLot", "CurrentZoning", "Topography", "SteepSlopeHazard", "LandslideHazard"]):
    ch["pin"] = ch.Major.str.strip().str.zfill(6) + ch.Minor.str.strip().str.zfill(4)
    for r in ch[ch.pin.isin(pins)].itertuples():
        fact[r.pin] = (str(r.PresentUse).strip(), float(r.SqFtLot or 0), str(r.CurrentZoning or "").strip(),
                       str(r.Topography or "").strip() == "1", str(r.SteepSlopeHazard).strip() == "Y", str(r.LandslideHazard).strip() == "Y")
bldg = {}
for ch in pd.read_csv(SRC + "EXTR_ResBldg.csv", dtype=str, encoding="latin-1", chunksize=200_000, usecols=["Major", "Minor", "SqFt1stFloor", "SqFtGarageAttached"]):
    ch["pin"] = ch.Major.str.strip().str.zfill(6) + ch.Minor.str.strip().str.zfill(4)
    for r in ch[ch.pin.isin(pins)].itertuples():
        bldg[r.pin] = bldg.get(r.pin, 0) + float(r.SqFt1stFloor or 0) + float(r.SqFtGarageAttached or 0)
print("assessor facts", len(fact), "res buildings", len(bldg), flush=True)

ROW, SCHOOL = {"332"}, {"184", "185"}
polys, pinlist = [], []
for r in near:
    try:
        g = Polygon([xy(x, y) for x, y in r[4]])
        if not g.is_valid: g = g.buffer(0)
        if g.is_empty or g.area < 5: continue
        if g.geom_type == "MultiPolygon": g = max(g.geoms, key=lambda p: p.area)
    except Exception:
        continue
    polys.append(g); pinlist.append(r[0])
use = [fact.get(p, ("",))[0] for p in pinlist]
lotpoly = [i for i, u in enumerate(use) if u not in ROW]           # rights of way that are parcels count as open space
tree = STRtree([polys[i] for i in lotpoly])
schools = [polys[i] for i, u in enumerate(use) if u in SCHOOL]
stree = STRtree(schools)
print("lot polygons", len(lotpoly), "school lots", len(schools), flush=True)

# ---------- OpenStreetMap ----------
bpolys = []
seen = set()
for f in glob.glob(OSM + "bldg_*.json"):
    for e in json.load(open(f))["elements"]:
        if e["id"] in seen or "geometry" not in e: continue
        seen.add(e["id"])
        try:
            g = Polygon([xy(p["lon"], p["lat"]) for p in e["geometry"]])
            if not g.is_valid: g = g.buffer(0)
            if g.area >= 4: bpolys.append(g)
        except Exception:
            pass
btree = STRtree(bpolys)
tr = json.load(open(OSM + "transit.json"))["elements"]
bus = [xy(e["lon"], e["lat"]) for e in tr if (e.get("tags") or {}).get("highway") == "bus_stop" or (e.get("tags") or {}).get("bus") == "yes"]
lrt = [xy(e["lon"], e["lat"]) for e in tr if (e.get("tags") or {}).get("railway") == "station" or (e.get("tags") or {}).get("light_rail") == "yes"]
bustree, lrttree = STRtree([Point(p) for p in bus]), STRtree([Point(p) for p in lrt])
print("OSM buildings", len(bpolys), "bus stops", len(bus), "Link stations", len(lrt), flush=True)

# ---------- per parcel ----------
DIST = np.array([1.2, 2.5, 4, 5.5, 7, 8.5, 10, 13, 16, 20, 25, 30])
idx_of = {p: i for i, p in enumerate(pinlist)}
targets = [idx_of[r[0]] for r in inz if r[0] in idx_of]
OUTR = {k: [] for k in ["pin", "cov", "ce", "pos", "gs", "gf", "gr", "cor", "aly", "sch", "bus", "lrt", "topo"]}
lotidx = np.array(lotpoly)


def frontage(i, g):
    """[(kind, length m, angle deg, outward normal)] for each edge that faces a gap (street / alley / open)"""
    s = g.simplify(.8)
    c = list(s.exterior.coords)
    edges = []
    for (x1, y1), (x2, y2) in zip(c, c[1:]):
        L = math.hypot(x2 - x1, y2 - y1)
        if L < 3: continue
        dx, dy = (x2 - x1) / L, (y2 - y1) / L
        nx, ny = -dy, dx
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        if g.contains(Point(mx + .6 * nx, my + .6 * ny)): nx, ny = -nx, -ny
        edges.append((mx, my, nx, ny, L, math.degrees(math.atan2(dy, dx)) % 180))
    if not edges: return []
    pts = [Point(mx + d * nx, my + d * ny) for (mx, my, nx, ny, L, a) in edges for d in DIST]
    hit = np.zeros(len(pts), bool)
    pi, ti = tree.query(pts, predicate="intersects")
    own = lotidx[ti] != i
    hit[pi[own]] = True
    hit = hit.reshape(len(edges), len(DIST))
    out = []
    for e, h in zip(edges, hit):
        if h[0]: continue                                            # a neighbour right there: shared lot line
        first = np.argmax(h) if h.any() else -1
        w = DIST[first] if first >= 0 else 99
        kind = "alley" if w <= 8.5 else "street" if w <= 30 else "open"
        out.append((kind, e[4], e[5], (e[2], e[3])))
    return out


def angdiff(a, b):
    d = abs(a - b) % 180
    return min(d, 180 - d)


for n, i in enumerate(targets):
    g, pin = polys[i], pinlist[i]
    u, lotsf, zone, topo, steep, slide = fact.get(pin, ("", g.area * M2SF, "", False, False, False))
    lot_m2 = g.area
    fr = frontage(i, g)
    st = [f for f in fr if f[0] == "street" and f[1] >= 6]
    al = [f for f in fr if f[0] == "alley" and f[1] >= 6]
    cor = int(any(angdiff(a[2], b[2]) >= 45 for k, a in enumerate(st) for b in st[k + 1:]))
    # buildings on the lot
    bi = btree.query(g, predicate="intersects")
    parts = []
    for k in bi:  # keep only the area pieces of each building inside the lot (a building touching the line gives lines/points)
        x_ = g.intersection(bpolys[k])
        polys_ = [x_] if x_.geom_type == "Polygon" else [q for q in getattr(x_, "geoms", []) if q.geom_type == "Polygon"]
        if sum(q.area for q in polys_) >= 15: parts += [q for q in polys_ if q.area >= 1]
    barea = sum(p.area for p in parts)
    if parts:
        cov, ce = round(100 * barea / lot_m2), 0
    elif bldg.get(pin):
        cov, ce = round(100 * bldg[pin] / max(lotsf, 1)), 1         # Assessor estimate, no outline
    else:
        cov, ce = 0, 0
    # house position along the main street frontage
    pos, gs, gf, gr = "V" if not parts and not bldg.get(pin) else "?", -1, -1, -1
    if parts and st:
        main = max(st, key=lambda f: f[1])
        fx, fy = main[3]; sx, sy = -fy, fx
        lc = np.array(g.exterior.coords)
        bc = np.vstack([np.array(p.exterior.coords) for p in parts])
        dl, sl = lc @ (fx, fy), lc @ (sx, sy)
        db, sb = bc @ (fx, fy), bc @ (sx, sy)
        gf, gr = (dl.max() - db.max()), (db.min() - dl.min())
        gs = max(sb.min() - sl.min(), sl.max() - sb.max())
        gf, gr, gs = round(gf * M2FT), round(gr * M2FT), round(gs * M2FT)
        pos = "S" if gs >= 25 else "B" if gf >= 45 else "F" if gr >= 45 else "C"
    elif parts:
        pos = "?"
    c = g.centroid
    sch = stree.query_nearest(g, return_distance=True, max_distance=1500)
    schd = round(float(sch[1][0]) * M2FT) if len(sch[0]) else 9999
    b = bustree.query_nearest(c, return_distance=True, max_distance=2000)
    busd = round(float(b[1][0]) * M2FT) if len(b[0]) else 9999
    lr = lrttree.query_nearest(c, return_distance=True, max_distance=5000)
    lrtd = round(float(lr[1][0]) * M2FT) if len(lr[0]) else 99999
    for k, v in zip(OUTR, [pin, min(cov, 100), ce, pos, gs, gf, gr, cor, int(bool(al)), min(schd, 9999), min(busd, 9999), min(lrtd, 99999),
                           int(topo) | (2 if steep else 0) | (4 if slide else 0)]):
        OUTR[k].append(v)
    if n % 5000 == 0: print(f"  {n}/{len(targets)}", flush=True)

# ---------- ZIP outlines (union of each ZIP's parcels, gaps closed) ----------
zipout = {}
for zc in ZIPS:
    gs_ = [polys[idx_of[r[0]]] for r in inz if r[2] == zc and r[0] in idx_of]
    if not gs_: continue
    u = shapely.union_all([p.buffer(12) for p in gs_]).buffer(-12).simplify(10)
    geoms = [u] if u.geom_type == "Polygon" else list(u.geoms)
    zipout[zc] = [[[round(v, 5) for v in ll(x, y)][::-1] for x, y in p.exterior.coords] for p in geoms if p.area > 20000]
json.dump(zipout, open(OUT + "zips.json", "w"), separators=(",", ":"))
raw = json.dumps(OUTR, separators=(",", ":")).encode()
open(OUT + "fit.gz.txt", "w").write(base64.b64encode(gzip.compress(raw, 9)).decode())
json.dump({"zips": ZIPS, "n": len(OUTR["pin"]), "osm_buildings": len(bpolys), "bus_stops": len(bus), "link_stations": len(lrt)},
          open(OUT + "meta.json", "w"))
pos = pd.Series(OUTR["pos"]).value_counts().to_dict()
print("done", len(OUTR["pin"]), "parcels; positions", pos, "; corner", sum(OUTR["cor"]), "; alley", sum(OUTR["aly"]),
      "; fit", os.path.getsize(OUT + "fit.gz.txt") // 1024, "KB; zips", os.path.getsize(OUT + "zips.json") // 1024, "KB")
