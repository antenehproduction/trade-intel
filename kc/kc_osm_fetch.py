"""Downloads OpenStreetMap building outlines, bus stops and Link light-rail stations for an area (Overpass API, public data).
  python kc/kc_osm_fetch.py [ZIP ...]          default: the north Seattle / Shoreline ZIPs of the site-fit search
Resumable: one file per tile in data/kc/osm/. Polite: one request at a time, a pause between tiles, retries with backoff.
Writes only geometry and tags needed here (building outlines; stop/station points with names). No personal data."""
import glob, json, os, sys, time
import requests

ZIPS = sys.argv[1:] or "98155 98133 98177 98125 98117 98103 98105 98195 98112 98102 98109 98119 98199 98115".split()
OUT = "data/kc/osm/"
URLS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter", "https://overpass.private.coffee/api/interpreter"]
os.makedirs(OUT, exist_ok=True)

# bounding box of the ZIPs' parcels (+ ~1 km so edge lots see their nearest stops)
lo, hi = [999, 999], [-999, -999]
Z = set(ZIPS)
for f in glob.glob("data/kc/county_parcels/*.json"):
    for r in json.load(open(f)):
        if r[2] in Z and r[4]:
            for x, y in r[4]:
                lo = [min(lo[0], x), min(lo[1], y)]; hi = [max(hi[0], x), max(hi[1], y)]
lo = [lo[0] - .012, lo[1] - .009]; hi = [hi[0] + .012, hi[1] + .009]
print("bbox", lo, hi, flush=True)


def get(q, name, tries=9):
    path = OUT + name
    if os.path.exists(path): return json.load(open(path))
    for k in range(tries):
        url = URLS[k % len(URLS)]  # rotate public mirrors when one is busy
        try:
            r = requests.post(url, data={"data": q}, timeout=300, headers={"User-Agent": "kc-trade-intel/1.0 (site-fit research)"})
            if r.status_code == 200:
                d = r.json(); json.dump(d, open(path, "w")); return d
            print("  http", r.status_code, url.split("/")[2], "retry", k, flush=True)
        except Exception as e:
            print("  error", e, "retry", k, flush=True)
        time.sleep(10 + 10 * (k // len(URLS)))
    if tries < 9: return None
    raise SystemExit(f"Overpass failed for {name}")


# transit (one query, small)
b = f"{lo[1]},{lo[0]},{hi[1]},{hi[0]}"
t = get(f"""[out:json][timeout:180];(node["highway"="bus_stop"]({b});node["public_transport"="platform"]["bus"="yes"]({b});
  node["railway"="station"]["station"="light_rail"]({b});node["railway"="station"]["subway"="yes"]({b});
  node["public_transport"="station"]["light_rail"="yes"]({b}););out;""", "transit.json")
print("transit nodes", len(t["elements"]), flush=True)

# buildings, tile by tile
DX, DY = .03, .02
tiles = []
x = lo[0]
while x < hi[0]:
    y = lo[1]
    while y < hi[1]:
        tiles.append((round(y, 4), round(x, 4), round(min(y + DY, hi[1]), 4), round(min(x + DX, hi[0]), 4))); y += DY
    x += DX
def tile(s, w, nn, e, depth=0):
    """one tile; a dense tile that times out (502/504) is split into four smaller ones"""
    name = f"bldg_{s}_{w}.json" if depth == 0 else f"bldg_{s}_{w}_{nn}_{e}.json"
    fresh = not os.path.exists(OUT + name)
    d = get(f'[out:json][timeout:240];way["building"]({s},{w},{nn},{e});out geom;', name, tries=3 if depth < 2 else 9)
    if d is None:
        ms, mw = round((s + nn) / 2, 5), round((w + e) / 2, 5)
        print(f"  splitting {name}", flush=True)
        return sum(tile(a, b, c, d_, depth + 1) for a, b, c, d_ in [(s, w, ms, mw), (s, mw, ms, e), (ms, w, nn, mw), (ms, mw, nn, e)])
    if fresh: time.sleep(4)
    return len(d["elements"])


n = 0
for i, (s, w, nn, e) in enumerate(tiles):
    c = tile(s, w, nn, e); n += c
    print(f"tile {i + 1}/{len(tiles)}: {c} buildings", flush=True)
print("buildings total (tiles overlap at edges)", n)
