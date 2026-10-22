"""Countywide basemap for the map page (no tile servers allowed): jurisdictions (land), freeways, arterials, lakes.
Writes data/kc/kc_base.json {"cities":[{"n":name,"r":[rings]}], "fwy":[paths], "art":[paths], "lakes":[rings]} with
delta-encoded micro-degree coordinates. Run with cwd = kit dir."""
import json, time
import requests

S = requests.Session(); S.headers["User-Agent"] = "TradeIntel research (public records)"
B = "https://gismaps.kingcounty.gov/arcgis/rest/services/"


def enc(c):
    pts = [(round(x * 1e6), round(y * 1e6)) for x, y in c]
    out = [pts[0][0], pts[0][1]]
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        if (bx, by) != (ax, ay): out += [bx - ax, by - ay]
    return out


def fetch(url, fields, gen, where="1=1"):
    feats, off = [], 0
    while True:
        for i in range(4):
            try:
                j = S.post(url + "/query", data={"where": where, "outFields": fields, "returnGeometry": "true", "outSR": 4326,
                                                 "geometryPrecision": 5, "maxAllowableOffset": gen, "resultOffset": off,
                                                 "resultRecordCount": 1000, "f": "json"}, timeout=180).json(); break
            except Exception:
                time.sleep(5)
        fs = j.get("features", []); feats += fs; off += len(fs)
        if not j.get("exceededTransferLimit") and len(fs) < 1000: return feats


out = {}
c = fetch(B + "Administration/KingCo_AdministrativeAreas/MapServer/2", "*", 0.0003)
name_f = next((k for k in c[0]["attributes"] if k.upper() in ("CITYNAME", "NAME", "JURIS", "CITY_NAME")), None) if c else None
print("city fields", list(c[0]["attributes"])[:10] if c else None)
out["cities"] = [{"n": f["attributes"].get(name_f) if name_f else "", "r": [enc(r) for r in f["geometry"]["rings"] if len(r) > 3]} for f in c]
out["fwy"] = [enc(p) for f in fetch(B + "Roads/KingCo_Roads/MapServer/4", "OBJECTID", 0.0002) for p in f["geometry"]["paths"] if len(p) > 1]
out["art"] = [enc(p) for f in fetch(B + "Roads/KingCo_Roads/MapServer/5", "OBJECTID", 0.00025) for p in f["geometry"]["paths"] if len(p) > 1]
out["lakes"] = [enc(r) for f in fetch(B + "Hydro/KingCo_Hydrographic/MapServer/2", "OBJECTID", 0.0002) for r in f["geometry"]["rings"] if len(r) > 3]
json.dump(out, open("data/kc/kc_base.json", "w"), separators=(",", ":"))
import os
print({k: len(v) for k, v in out.items()}, os.path.getsize("data/kc/kc_base.json") // 1024, "KB")
