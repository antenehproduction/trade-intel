"""Download every King County parcel (address, ZIP, city, simplified outline) for countywide property cards and search.
  python kc/kc_county_parcels.py        (cwd = kit dir; resumable; ~640 requests of 1,000 parcels)
Source: KingCo_PropertyInfo/MapServer/2 (public). Writes data/kc/county_parcels/<first OBJECTID>.json, one file per page:
  [[PIN, address, zip, city, [[lng, lat] ...outer ring, 6 decimals]], ...]. No owner or taxpayer fields are requested."""
import json, os, time
import requests

URL = "https://gismaps.kingcounty.gov/arcgis/rest/services/Property/KingCo_PropertyInfo/MapServer/2/query"
OUT = "data/kc/county_parcels/"
os.makedirs(OUT, exist_ok=True)
S = requests.Session(); S.headers["User-Agent"] = "trade-intel research (public records)"


def get(params, tries=5):
    for t in range(tries):
        try:
            j = S.get(URL, params={**params, "f": "json"}, timeout=180).json()
            if "error" not in j: return j
        except Exception as e:  # network hiccup
            j = {"error": str(e)}
        time.sleep(3 * (t + 1))
    raise RuntimeError(j)


ids = get({"where": "1=1", "returnIdsOnly": "true"})["objectIds"]
ids.sort()
print("parcels", len(ids), flush=True)
done = {int(f[:-5]) for f in os.listdir(OUT) if f.endswith(".json")}
for k in range(0, len(ids), 1000):
    chunk = ids[k:k + 1000]
    if chunk[0] in done: continue
    j = get({"where": f"OBJECTID>={chunk[0]} AND OBJECTID<={chunk[-1]}", "outFields": "PIN,ADDR_FULL,ZIP5,CTYNAME,POSTALCTYNAME",
             "returnGeometry": "true", "outSR": 4326, "geometryPrecision": 6, "maxAllowableOffset": 0.000015})
    rows = []
    for f in j.get("features", []):
        a, g = f["attributes"], f.get("geometry") or {}
        rings = g.get("rings") or []
        ring = max(rings, key=len) if rings else []
        rows.append([a.get("PIN"), (a.get("ADDR_FULL") or "").strip(), a.get("ZIP5") or "",
                     (a.get("CTYNAME") or a.get("POSTALCTYNAME") or "").strip(), ring])
    json.dump(rows, open(OUT + f"{chunk[0]}.json", "w"), separators=(",", ":"))
    if (k // 1000) % 25 == 0: print(k + len(chunk), "/", len(ids), flush=True)
    time.sleep(0.3)  # polite
print("done", flush=True)
