"""Comparable-sales pool for the property cards: every arm's-length residential sale in King County since 2023-10.
Writes data/kc/details/comps.json (and the packed copy) as rows:
  [lng5, lat5, priceK, sqft, lot, yb, stories10, grade, beds, baths4, ptype, "YYYY-MM", address, newc]
ptype: 0 detached house, 1 townhome, 2 duplex / multi-unit (2-4), 3 house + ADU/DADU (2+ buildings)
Arm's length = statutory or plain warranty deed, sale reason "None", one parcel on the excise affidavit, price >= $100k,
residential principal use, and the house standing at the time of sale (year built <= sale year).
No names are read. Run with cwd = kit dir."""
import glob, json, os, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np, pandas as pd, requests

SRC, K = "data/kc_assessor/csv/", "data/kc/"
SINCE = "2023-10-01"
R = lambda f, **kw: pd.read_csv(SRC + f, dtype=str, encoding="latin-1", **kw)
pin = lambda df: df.Major.str.strip().str.zfill(6) + df.Minor.str.strip().str.zfill(4)

chunks = []
for ch in R("EXTR_RPSale.csv", usecols=["ExciseTaxNbr", "Major", "Minor", "DocumentDate", "SalePrice", "PrincipalUse", "SaleInstrument",
                                        "SaleReason"], chunksize=500_000):
    ch["date"] = pd.to_datetime(ch.DocumentDate, format="%m/%d/%Y", errors="coerce")
    chunks.append(ch[ch.date >= SINCE])
s = pd.concat(chunks)
s["price"] = pd.to_numeric(s.SalePrice, errors="coerce")
s["pin"] = pin(s)
multi = s.ExciseTaxNbr.map(s.ExciseTaxNbr.value_counts()) > 1
s = s[(~multi) & (s.price >= 100_000) & s.SaleInstrument.str.strip().isin(["2", "3"]) & (s.SaleReason.str.strip() == "1")
      & (s.PrincipalUse.str.strip() == "6")]
print("arm's-length residential sales", len(s), flush=True)

rb = R("EXTR_ResBldg.csv", usecols=["Major", "Minor", "BldgNbr", "NbrLivingUnits", "Address", "Stories", "BldgGrade", "SqFtTotLiving",
                                    "Bedrooms", "BathFullCount", "Bath3qtrCount", "BathHalfCount", "YrBuilt"])
rb["pin"] = pin(rb)
for c in ["NbrLivingUnits", "Stories", "BldgGrade", "SqFtTotLiving", "Bedrooms", "BathFullCount", "Bath3qtrCount", "BathHalfCount", "YrBuilt"]:
    rb[c] = pd.to_numeric(rb[c], errors="coerce").fillna(0)
rb = rb[rb.pin.isin(set(s.pin))]
g = rb.groupby("pin")
bld = pd.DataFrame({"n": g.size(), "units": g.NbrLivingUnits.max(), "sqft": g.SqFtTotLiving.sum(), "yb": g.YrBuilt.max(),
                    "stories": g.Stories.max(), "grade": g.BldgGrade.max(), "beds": g.Bedrooms.sum(),
                    "baths": g.BathFullCount.sum() + .75 * g.Bath3qtrCount.sum() + .5 * g.BathHalfCount.sum(),
                    "addr": g.Address.first().str.replace(r"\s+", " ", regex=True).str.strip()})
par = R("EXTR_Parcel.csv", usecols=["Major", "Minor", "PresentUse", "SqFtLot"])
par["pin"] = pin(par); par = par[par.pin.isin(set(s.pin))].drop_duplicates("pin").set_index("pin")
bld["lot"] = pd.to_numeric(par.SqFtLot, errors="coerce").reindex(bld.index)
use = par.PresentUse.str.strip().reindex(bld.index)
bld["ptype"] = np.select([use == "29", use.isin(["3", "4", "5"]) | (bld.units >= 2), bld.n >= 2, bld.lot < 2600],
                         [1, 2, 3, 1], 0)
bld = bld[(bld.sqft >= 400) & ~use.isin(["8", "38", "20"])]
s = s.join(bld, on="pin", how="inner")
s = s[s.yb <= s.date.dt.year]

# parcel centroids: reuse kc_geo.json and the county parcel outlines (kc_county_parcels.py); fetch only what neither has
geo = json.load(open(K + "kc_geo.json"))
cen = {p: v["c"] for p, v in geo.items()}
want = set(s.pin) - set(cen)
for f in glob.glob(K + "county_parcels/*.json"):
    for r in json.load(open(f)):
        if r[0] in want and r[4]:
            xs = [q[0] for q in r[4]]; ys = [q[1] for q in r[4]]; cen[r[0]] = [(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2]
need = sorted(set(s.pin) - set(cen))
print("centroids to fetch", len(need), flush=True)
S = requests.Session(); S.headers["User-Agent"] = "TradeIntel research (public records)"
URL = "https://gismaps.kingcounty.gov/arcgis/rest/services/Property/KingCo_Parcels/MapServer/0/query"


def fetch(chunk):
    for i in range(5):
        try:
            j = S.post(URL, data={"where": "PIN IN (%s)" % ",".join(f"'{p}'" for p in chunk), "outFields": "PIN", "returnGeometry": "true",
                                  "outSR": 4326, "maxAllowableOffset": 0.00005, "geometryPrecision": 6, "f": "json"}, timeout=120).json()
            out = {}
            for f in j.get("features", []):
                pts = [q for r in (f.get("geometry") or {}).get("rings", []) for q in r]
                if pts:
                    xs = [a for a, _ in pts]; ys = [b for _, b in pts]
                    out[f["attributes"]["PIN"]] = [(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2]
            return out
        except Exception:
            time.sleep(3 * (i + 1))
    return {}


with ThreadPoolExecutor(6) as ex:
    for res in ex.map(fetch, [need[i:i + 250] for i in range(0, len(need), 250)]):
        cen.update(res)
s = s[s.pin.isin(cen)]
rows = [[round(cen[p][0] * 1e5), round(cen[p][1] * 1e5), int(pr / 1000), int(sq), int(lot) if lot == lot else 0, int(yb), int(st * 10),
         int(gr), int(bd), int(round(ba * 4)), int(pt), d.strftime("%Y-%m"), a, 1 if (d.year - yb) <= 1 else 0]
        for p, pr, sq, lot, yb, st, gr, bd, ba, pt, d, a in zip(s.pin, s.price, s.sqft, s.lot, s.yb, s.stories, s.grade, s.beds, s.baths,
                                                                s.ptype, s.date, s.addr)]
for out in (K + "details/comps.json", K + "details_packed/comps.json"):
    if os.path.isdir(os.path.dirname(out)):
        json.dump(rows, open(out, "w"), separators=(",", ":"))
print("comps", len(rows), "| by type", pd.Series([r[10] for r in rows]).value_counts().to_dict(),
      "| MB", round(os.path.getsize(K + "details/comps.json") / 1048576, 2), flush=True)
