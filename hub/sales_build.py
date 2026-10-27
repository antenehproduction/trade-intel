"""Comps store: every recorded residential and land sale in King County since July 2023, with the lot and
building facts the comps engine adjusts for. Reads the Assessor extracts in data/kc_assessor/csv/ in chunks,
so it runs on a small machine. Buyer and seller names are never read.

  python -m hub.sales_build          (about 5 minutes; rerun after each monthly Assessor download, SOP 6)
Writes data/hub/sales.pkl.
"""
import json, os, time
import pandas as pd

from .config import DATA, HUB

SRC = os.path.join(DATA, "kc_assessor", "csv")
SINCE = "2023-07-01"
R = lambda f, **kw: pd.read_csv(os.path.join(SRC, f), dtype=str, encoding="latin-1", **kw)
pinof = lambda d: d.Major.str.strip().str.zfill(6) + d.Minor.str.strip().str.zfill(4)
num = lambda s: pd.to_numeric(s, errors="coerce")

# sale warnings that make a sale not arm's-length (LookUp type 7). 10 = tear down is kept: it is a land sale.
NOT_MARKET = {"7", "8", "9", "11", "12", "13", "14", "15", "16", "17", "18", "19", "20", "21", "22", "23", "24", "25", "29", "31", "32", "33",
              "37", "38", "39", "40", "41", "42", "43", "44", "45", "46", "50", "51", "52", "53", "54", "55", "57", "59", "60", "61", "62", "64",
              "66", "67", "68", "69", "70", "71", "72", "74"}
HOUSE_USE = {"2": "house", "6": "house", "9": "house", "29": "townhome", "3": "duplex", "4": "triplex", "5": "fourplex", "300": "vacant", "301": "vacant"}


def build():
    t0 = time.time()
    sa = []
    for ch in R("EXTR_RPSale.csv", chunksize=400_000, usecols=["ExciseTaxNbr", "Major", "Minor", "DocumentDate", "SalePrice", "PropertyType",
                                                                "PrincipalUse", "SaleInstrument", "SaleReason", "SaleWarning"]):
        ch["date"] = pd.to_datetime(ch.DocumentDate, format="%m/%d/%Y", errors="coerce")
        ch = ch[(ch.date >= SINCE) & (num(ch.SalePrice) >= 50_000)]
        ch["pin"] = pinof(ch); sa.append(ch)
    S = pd.concat(sa, ignore_index=True)
    S["price"] = num(S.SalePrice).astype(int)
    S["parcels"] = S.ExciseTaxNbr.map(S.ExciseTaxNbr.value_counts())
    S["warn"] = S.SaleWarning.fillna("").str.split().apply(lambda w: [x for x in w if x])
    S["teardown"] = S.warn.apply(lambda w: "10" in w)
    S["builder"] = S.warn.apply(lambda w: "56" in w or "4" in w)
    S["changed"] = S.warn.apply(lambda w: "26" in w)      # house changed since the sale: the record no longer shows what sold
    S["arms"] = ((S.parcels == 1) & S.SaleInstrument.str.strip().isin(["2", "3"]) & (S.SaleReason.str.strip() == "1")
                 & ~S.warn.apply(lambda w: bool(NOT_MARKET.intersection(w))))
    S["ptype"] = S.PropertyType.str.strip()
    S = S[S.arms][["ExciseTaxNbr", "pin", "date", "price", "ptype", "teardown", "builder", "changed"]].reset_index(drop=True)
    pins = set(S.pin)
    print(f"{len(S):,} arm's-length sales since {SINCE} on {len(pins):,} parcels ({time.time() - t0:.0f}s)", flush=True)

    fa, areas = [], []
    for ch in R("EXTR_Parcel.csv", chunksize=200_000, usecols=["Major", "Minor", "Area", "SubArea", "CurrentZoning", "PresentUse", "SqFtLot", "TrafficNoise",
                                                                "PowerLines", "MtRainier", "Olympics", "Cascades", "Territorial", "SeattleSkyline", "PugetSound",
                                                                "LakeWashington", "LakeSammamish", "SmallLakeRiverCreek", "OtherView", "WfntLocation"]):
        ch["pin"] = pinof(ch); ch["area"] = ch.Area.str.strip() + "-" + ch.SubArea.str.strip()
        areas.append(ch[["pin", "area"]]); fa.append(ch[ch.pin.isin(pins)])
    # the Assessor's market neighborhood (area-subarea) for every parcel: the comps engine's location term
    pd.concat(areas).drop_duplicates("pin").set_index("pin").area.astype("category").to_pickle(os.path.join(HUB, "areas.pkl"))
    F = pd.concat(fa).drop_duplicates("pin").set_index("pin")
    views = ["MtRainier", "Olympics", "Cascades", "Territorial", "SeattleSkyline", "PugetSound", "LakeWashington", "LakeSammamish", "SmallLakeRiverCreek", "OtherView"]
    P = pd.DataFrame({"area": F.area, "zone": F.CurrentZoning.str.strip(), "use": F.PresentUse.str.strip(), "lot": num(F.SqFtLot),
                      "noise": num(F.TrafficNoise).fillna(0) > 0, "power": F.PowerLines.str.strip() == "Y",
                      "view": sum(num(F[v]).fillna(0) for v in views) > 0, "water": num(F.WfntLocation).fillna(0) > 0})
    print(f"parcels joined ({time.time() - t0:.0f}s)", flush=True)

    ba = []
    for ch in R("EXTR_ResBldg.csv", chunksize=200_000, usecols=["Major", "Minor", "NbrLivingUnits", "SqFtTotLiving", "SqFtFinBasement", "SqFtGarageAttached",
                                                                 "SqFtGarageBasement", "Bedrooms", "BathFullCount", "Bath3qtrCount", "BathHalfCount",
                                                                 "YrBuilt", "YrRenovated", "Condition", "BldgGrade", "Stories"]):
        ch["pin"] = pinof(ch); ba.append(ch[ch.pin.isin(pins)])
    B = pd.concat(ba)
    for c in B.columns.drop(["Major", "Minor", "pin"]): B[c] = num(B[c]).fillna(0)
    B["baths"] = B.BathFullCount + .75 * B.Bath3qtrCount + .5 * B.BathHalfCount
    B["garage"] = (B.SqFtGarageAttached + B.SqFtGarageBasement) > 0
    g = B.sort_values("SqFtTotLiving", ascending=False).groupby("pin")
    H = pd.DataFrame({"nb": g.size(), "units": g.NbrLivingUnits.sum(), "sf": g.SqFtTotLiving.sum(), "bsmt_fin": g.SqFtFinBasement.first(),
                      "beds": g.Bedrooms.sum(), "baths": g.baths.sum(), "yb": g.YrBuilt.first(), "yr_reno": g.YrRenovated.max(),
                      "cond": g.Condition.first(), "grade": g.BldgGrade.first(), "garage": g.garage.max(), "stories": g.Stories.first()})
    print(f"buildings joined ({time.time() - t0:.0f}s)", flush=True)

    # lat / lng / address / city from the parcel download, read file by file through the sorted PIN index
    from .gis import _pin_index, index_row
    want = {}
    with open(_pin_index(), newline="") as fh:
        for line in fh:
            pin, f, i = index_row(line)
            if pin in pins: want.setdefault(f, []).append((pin, i))
    loc = {}
    for f, rows in want.items():
        data = json.load(open(os.path.join(DATA, "kc", "county_parcels", f)))
        for pin, i in rows:
            r = data[i]
            if r[4]: loc[pin] = (r[1], r[2], r[3], sum(p[1] for p in r[4]) / len(r[4]), sum(p[0] for p in r[4]) / len(r[4]))
    L = pd.DataFrame.from_dict(loc, orient="index", columns=["addr", "zip", "city", "lat", "lng"])
    print(f"locations joined ({time.time() - t0:.0f}s)", flush=True)

    S = S.join(P, on="pin").join(H, on="pin").join(L, on="pin")
    S = S[S.lat.notna()]
    S["kind"] = S.use.map(HOUSE_USE).fillna("other")
    S.loc[S.ptype == "1", "kind"] = "vacant"
    S.loc[S.teardown, "kind"] = "teardown"
    S.loc[(S.kind == "house") & (S.yb > S.date.dt.year) & (S.nb.fillna(0) <= 1), "kind"] = "teardown"   # sold, then a new house went up
    os.makedirs(HUB, exist_ok=True)
    S.to_pickle(os.path.join(HUB, "sales.pkl"))
    print(f"saved {len(S):,} sales: " + ", ".join(f"{k} {v:,}" for k, v in S.kind.value_counts().items()) + f" ({time.time() - t0:.0f}s)")
    return S


if __name__ == "__main__":
    build()
