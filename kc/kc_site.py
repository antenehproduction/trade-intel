"""Countywide site lookup for feasibility studies (any King County address).
  python kc_site.py "15308 5th Ave NE, Shoreline" [--radius-mi 0.75] [--out data/kc/sites]
Returns parcel (PIN, polygon, lot size), jurisdiction and zoning (Assessor), terrain (USGS 3DEP), trees (KC 2021 lidar),
land cover (KC 2023), and new-construction sales comps within the radius (Assessor sales of homes built 2017+).
No individual owner names are read or written. Run with cwd = kit dir."""
import argparse, json, math, os, re, sys
import numpy as np, pandas as pd, requests
from shapely.geometry import Point, Polygon, shape

S = requests.Session(); S.headers["User-Agent"] = "TradeIntel research (public records)"
GEOCODE = "https://gismaps.kingcounty.gov/arcgis/rest/services/Address/%s/GeocodeServer/findAddressCandidates"
PARCELS = "https://gismaps.kingcounty.gov/arcgis/rest/services/Property/KingCo_Parcels/MapServer/0/query"
EPQS = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/getSamples"
TREES = ["https://services.arcgis.com/Ej0PsM5Aw677QF1W/arcgis/rest/services/Tree_Canopy_2021_Tree_Points__forrealthistime/FeatureServer/%d" % i
         for i in range(0, 12)]
LC = "https://services.arcgis.com/Ej0PsM5Aw677QF1W/arcgis/rest/services/2023_Land_Cover_Feature_Service/FeatureServer/0/query"
SRC = "data/kc_assessor/csv/"
FT = 3.28084


def j(url, method="get", **p):
    r = (S.post(url, data=p, timeout=120) if method == "post" else S.get(url, params=p, timeout=120))
    r.raise_for_status(); return r.json()


def geocode(addr):
    """Parcel-address points first (they carry the PIN), then the composite street locator."""
    for loc in ("KingCo_ParcelAddress_locator", "Composite_locator"):
        c = j(GEOCODE % loc, SingleLine=addr, outSR=4326, outFields="PIN,User_fld", maxLocations=3, f="json").get("candidates", [])
        c = [x for x in c if x["score"] >= 90]
        if c:
            b = max(c, key=lambda x: x["score"]); at = b.get("attributes", {})
            return b["location"]["x"], b["location"]["y"], b["address"], b["score"], (at.get("PIN") or at.get("User_fld") or None)
    sys.exit(f"Address not found: {addr}")


def esri_ring(poly):
    return json.dumps({"rings": [[list(p) for p in poly.exterior.coords][::-1]], "spatialReference": {"wkid": 4326}})


def parcel_at(x, y, pin_=None):
    if pin_:
        r = j(PARCELS, where=f"PIN='{pin_}'", outFields="PIN", returnGeometry="true", outSR=4326, f="json")["features"]
        if r:
            rings = [rg for rg in r[0]["geometry"]["rings"] if len(rg) >= 4]
            return pin_, Polygon(max(rings, key=lambda rg: Polygon(rg).area))
    r = j(PARCELS, geometry=f"{x},{y}", geometryType="esriGeometryPoint", inSR=4326, spatialRel="esriSpatialRelIntersects",
          outFields="PIN", returnGeometry="true", outSR=4326, f="json")["features"]
    if not r:  # geocode on street centerline: search 20 m around
        r = j(PARCELS, geometry=f"{x},{y}", geometryType="esriGeometryPoint", inSR=4326, distance=20, units="esriSRUnit_Meter",
              spatialRel="esriSpatialRelIntersects", outFields="PIN", returnGeometry="true", outSR=4326, f="json")["features"]
    f = r[0]
    rings = [rg for rg in f["geometry"]["rings"] if len(rg) >= 4]
    return f["attributes"]["PIN"], Polygon(max(rings, key=lambda rg: Polygon(rg).area))


def assessor(pin_):
    major, minor = pin_[:6], pin_[6:]
    par = None
    for ch in pd.read_csv(SRC + "EXTR_Parcel.csv", dtype=str, encoding="latin-1", chunksize=200_000,
                          usecols=["Major", "Minor", "DistrictName", "CurrentZoning", "PresentUse", "SqFtLot", "Topography",
                                   "PcntUnusable", "PlatName", "WfntLocation", "TrafficNoise", "PowerLines"]):
        m = ch[(ch.Major.str.zfill(6) == major) & (ch.Minor.str.zfill(4) == minor)]
        if len(m): par = m.iloc[0].to_dict(); break
    rb = pd.read_csv(SRC + "EXTR_ResBldg.csv", dtype=str, encoding="latin-1",
                     usecols=["Major", "Minor", "YrBuilt", "SqFtTotLiving", "Bedrooms", "BldgGrade", "NbrLivingUnits"])
    rb = rb[(rb.Major.str.zfill(6) == major) & (rb.Minor.str.zfill(4) == minor)]
    return par, rb.to_dict("records")


def terrain(lot, lat):
    KX, KY = 111320 * math.cos(math.radians(lat)), 110574
    minx, miny, maxx, maxy = lot.bounds
    step = max(2.0, math.sqrt((maxx - minx) * KX * (maxy - miny) * KY / 80))
    pts = [(x, y) for x in np.arange(minx + step / KX / 2, maxx, step / KX) for y in np.arange(miny + step / KY / 2, maxy, step / KY)
           if lot.contains(Point(x, y))][:100]
    r = j(EPQS, "post", geometry=json.dumps({"points": [[round(a, 7), round(b, 7)] for a, b in pts], "spatialReference": {"wkid": 4326}}),
          geometryType="esriGeometryMultipoint", returnFirstValueOnly="true", f="json")
    smp = {s["locationId"]: float(s["value"]) for s in r.get("samples", []) if s.get("value") not in (None, "NoData")}
    if len(smp) < 4: return {}
    A = np.array([[(pts[i][0] - minx) * KX, (pts[i][1] - miny) * KY, 1] for i in smp]); z = np.array(list(smp.values()))
    (gx, gy, _), *_ = np.linalg.lstsq(A, z, rcond=None)
    slope = math.hypot(gx, gy) * 100
    asp = (math.degrees(math.atan2(-gx, -gy)) + 360) % 360
    return {"slope_pct": round(slope, 1), "relief_ft": round((z.max() - z.min()) * FT, 1), "elev_ft": [round(z.min() * FT), round(z.max() * FT)],
            "downhill": ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][int((asp + 22.5) // 45) % 8],
            "terrain": "Flat" if slope < 5 else "Gentle" if slope < 10 else "Moderate" if slope < 15 else "Steep" if slope < 40 else "Very steep"}


def trees(lot):
    g, out = esri_ring(lot), []
    for u in TREES:
        try:
            r = j(u + "/query", "post", geometry=g, geometryType="esriGeometryPolygon", inSR=4326, spatialRel="esriSpatialRelContains",
                  outFields="Height", returnGeometry="true", outSR=4326, f="json")
            out += [[f["geometry"]["x"], f["geometry"]["y"], round(f["attributes"]["Height"] or 0)] for f in r.get("features", [])]
        except Exception:
            pass
    return out


def cover(lot):
    r = j(LC, "post", geometry=esri_ring(lot), geometryType="esriGeometryPolygon", inSR=4326, spatialRel="esriSpatialRelIntersects",
          outFields="Category", returnGeometry="true", outSR=4326, f="geojson")
    a = {}
    for f in r.get("features", []):
        try: a[f["properties"]["Category"]] = a.get(f["properties"]["Category"], 0) + shape(f["geometry"]).buffer(0).intersection(lot).area
        except Exception: pass
    return {k: round(100 * v / lot.area, 1) for k, v in sorted(a.items(), key=lambda kv: -kv[1]) if v / lot.area > .01}


def comps(x, y, radius_mi, since="2024-01-01"):
    d = radius_mi * 1609.34
    pins, off = [], 0
    while True:
        r = j(PARCELS, "post", geometry=f"{x},{y}", geometryType="esriGeometryPoint", inSR=4326, distance=d, units="esriSRUnit_Meter",
              spatialRel="esriSpatialRelIntersects", outFields="PIN", returnGeometry="true", returnCentroid="true", outSR=4326,
              resultOffset=off, resultRecordCount=2000, f="json")
        fs = r.get("features", [])
        for f in fs:
            rg = f["geometry"]["rings"][0]
            cx, cy = sum(p[0] for p in rg) / len(rg), sum(p[1] for p in rg) / len(rg)
            pins.append((f["attributes"]["PIN"], cx, cy))
        off += len(fs)
        if not r.get("exceededTransferLimit") and len(fs) < 2000: break
    loc = pd.DataFrame(pins, columns=["pin", "cx", "cy"]).drop_duplicates("pin")
    nb = pd.read_csv("data/kc/kc_newbuild.csv", dtype={"pin": str})
    nb = nb.merge(loc, on="pin")
    nb = nb[(nb.sale_date >= since) & nb.sale_psf.notna()]
    kx = 111320 * math.cos(math.radians(y)) / 1609.34; ky = 110574 / 1609.34
    nb["dist_mi"] = np.hypot((nb.cx - x) * kx, (nb.cy - y) * ky).round(2)
    nb = nb.sort_values("dist_mi")
    summ = nb.groupby("product").agg(n=("pin", "count"), median_price=("sale_price", "median"), median_sqft=("sqft", "median"),
                                     median_psf=("sale_psf", "median"), p25_psf=("sale_psf", lambda s: s.quantile(.25)),
                                     p75_psf=("sale_psf", lambda s: s.quantile(.75))).round(0)
    cols = ["address", "jurisdiction", "product", "yr_built", "sqft", "beds", "baths", "lot_sqft", "sale_date", "sale_price", "sale_psf",
            "builder_seller", "dist_mi"]
    return summ, nb[cols].head(40)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("address"); ap.add_argument("--radius-mi", type=float, default=0.75)
    ap.add_argument("--out", default="data/kc/sites"); a = ap.parse_args()
    x, y, matched, score, gpin = geocode(a.address)
    pin_, lot = parcel_at(x, y, gpin)
    par, bldgs = assessor(pin_)
    KX, KY = 111320 * math.cos(math.radians(y)) * FT, 110574 * FT
    res = {"input": a.address, "matched": matched, "score": score, "lng": x, "lat": y, "pin": pin_,
           "lot_sqft_gis": round(lot.area * KX * KY), "lot_bbox_ft": [round((lot.bounds[2] - lot.bounds[0]) * KX), round((lot.bounds[3] - lot.bounds[1]) * KY)],
           "assessor": par, "existing_buildings": bldgs, "terrain": terrain(lot, y)}
    t = trees(lot); res["trees"] = {"count": len(t), "heights_ft": sorted([h for _, _, h in t], reverse=True)}
    res["cover_pct"] = cover(lot)
    summ, near = comps(x, y, a.radius_mi)
    res["comps_summary"] = summ.reset_index().to_dict("records")
    os.makedirs(a.out, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "_", a.address.lower()).strip("_")[:60]
    json.dump(res | {"lot_ring": list(lot.exterior.coords), "tree_points": t}, open(f"{a.out}/{slug}.json", "w"), indent=1, default=str)
    near.to_csv(f"{a.out}/{slug}_comps.csv", index=False)
    print(json.dumps({k: v for k, v in res.items() if k != "comps_summary"}, indent=1, default=str))
    print(summ.to_string()); print(near.head(15).to_string())
