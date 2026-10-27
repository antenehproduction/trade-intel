"""Target list, step 1: every parcel in the 14 target ZIPs with lot, zoning, house, assessed value and sale
history, plus all arm's-length residential sales nearby since July 2024 (for value calibration). Run with cwd = kit dir:  python kc/kc_target_gather.py [out dir, default data/kc/target/]
Writes <out>/parcels.pkl and <out>/sales.pkl. No owner or taxpayer names are read."""
import glob, json, math, os, sys
import pandas as pd

OUT = sys.argv[1] if len(sys.argv) > 1 else "data/kc/target/"; os.makedirs(OUT, exist_ok=True)
ZIPS = set("98155 98133 98177 98125 98117 98103 98105 98195 98112 98102 98109 98119 98199 98115".split())
SRC = "data/kc_assessor/csv/"
LAT, LNG = 47.71442, -122.30481          # 11715 23rd Ave NE (PIN 2826049112)
KX = math.cos(math.radians(LAT)) * 69.17
R = lambda f, **kw: pd.read_csv(SRC + f, dtype=str, encoding="latin-1", **kw)
pinof = lambda d: d.Major.str.strip().str.zfill(6) + d.Minor.str.strip().str.zfill(4)

rows = []
for f in glob.glob("data/kc/county_parcels/*.json"):
    for r in json.load(open(f)):
        if not r[4]: continue
        y = sum(p[1] for p in r[4]) / len(r[4]); x = sum(p[0] for p in r[4]) / len(r[4])
        d = math.hypot((x - LNG) * KX, (y - LAT) * 69.05)
        if r[2] in ZIPS: rows.append(dict(pin=r[0], addr=r[1], zip=r[2], city=r[3], lat=y, lng=x, mi=d))
P = pd.DataFrame(rows).drop_duplicates("pin").set_index("pin")
print("parcels in the 14 ZIPs", len(P), flush=True)

lk = R("EXTR_LookUp.csv"); lk.columns = ["t", "i", "d"]; lk = lk.apply(lambda c: c.str.strip())
LU = {(t, i): d for t, i, d in lk.itertuples(index=False)}
fa = []
for ch in R("EXTR_Parcel.csv", chunksize=200_000, usecols=["Major", "Minor", "CurrentZoning", "SqFtLot", "PresentUse", "Topography", "SteepSlopeHazard",
                                                            "LandslideHazard", "PowerLines", "TrafficNoise", "Wetland", "Stream", "Unbuildable", "PcntUnusable"]):
    ch["pin"] = pinof(ch); fa.append(ch[ch.pin.isin(P.index)])
F = pd.concat(fa).set_index("pin")
P = P.join(pd.DataFrame({"zone": F.CurrentZoning.str.strip(), "lot": pd.to_numeric(F.SqFtLot, errors="coerce"),
                         "use": F.PresentUse.str.strip().map(lambda v: LU.get(("102", v), v)),
                         "topo": F.Topography.str.strip() == "1", "steep": F.SteepSlopeHazard.str.strip() == "Y", "slide": F.LandslideHazard.str.strip() == "Y",
                         "power": F.PowerLines.str.strip() == "Y", "noise": F.TrafficNoise.str.strip().fillna("0").ne("0"),
                         "wet": (F.Wetland.str.strip() == "Y") | (F.Stream.str.strip() == "Y"), "unusable": pd.to_numeric(F.PcntUnusable, errors="coerce").fillna(0)}))
ba = []
for ch in R("EXTR_ResBldg.csv", chunksize=200_000, usecols=["Major", "Minor", "BldgNbr", "NbrLivingUnits", "SqFtTotLiving", "SqFt1stFloor", "SqFtTotBasement",
                                                             "SqFtFinBasement", "SqFtGarageAttached", "Bedrooms", "BathFullCount", "Bath3qtrCount", "BathHalfCount",
                                                             "YrBuilt", "YrRenovated", "Condition", "BldgGrade", "HeatSource", "Stories"]):
    ch["pin"] = pinof(ch); ba.append(ch[ch.pin.isin(P.index)])
B = pd.concat(ba)
for c in ["NbrLivingUnits", "SqFtTotLiving", "SqFt1stFloor", "SqFtTotBasement", "SqFtFinBasement", "SqFtGarageAttached", "Bedrooms", "BathFullCount",
          "Bath3qtrCount", "BathHalfCount", "YrBuilt", "YrRenovated", "Condition", "BldgGrade", "Stories"]:
    B[c] = pd.to_numeric(B[c], errors="coerce").fillna(0)
B["baths"] = B.BathFullCount + .75 * B.Bath3qtrCount + .5 * B.BathHalfCount
B["oil"] = B.HeatSource.str.strip().isin(["1", "4"])
g = B.sort_values("SqFtTotLiving", ascending=False).groupby("pin")
H = pd.DataFrame({"nb": g.size(), "units": g.NbrLivingUnits.sum(), "sf": g.SqFtTotLiving.sum(), "sf1": g.SqFt1stFloor.first(),
                  "bsmt": g.SqFtTotBasement.first(), "bsmt_fin": g.SqFtFinBasement.first(), "gar": g.SqFtGarageAttached.first(),
                  "beds": g.Bedrooms.sum(), "baths": g.baths.sum(), "yb": g.YrBuilt.first(), "yr_reno": g.YrRenovated.max(),
                  "cond": g.Condition.first(), "grade": g.BldgGrade.first(), "oil": g.oil.max(), "stories": g.Stories.first()})
P = P.join(H)
va = []
for ch in R("EXTR_RPAcct_NoName.csv", chunksize=300_000, usecols=["Major", "Minor", "BillYr", "ApprLandVal", "ApprImpsVal", "TaxStat"]):
    ch["pin"] = pinof(ch); va.append(ch[ch.pin.isin(P.index)])
V = pd.concat(va)
V["BillYr"] = pd.to_numeric(V.BillYr, errors="coerce"); V = V.sort_values("BillYr").groupby("pin").last()
P = P.join(pd.DataFrame({"av_land": pd.to_numeric(V.ApprLandVal, errors="coerce"), "av_imps": pd.to_numeric(V.ApprImpsVal, errors="coerce"),
                         "av_year": V.BillYr, "taxstat": V.TaxStat.str.strip()}))
# sales: every recorded transfer for these parcels (for "last market sale"), arm's-length ones since 2024-07 for calibration
sa = []
for ch in R("EXTR_RPSale.csv", chunksize=500_000, usecols=["ExciseTaxNbr", "Major", "Minor", "DocumentDate", "SalePrice", "SaleInstrument", "SaleReason", "PrincipalUse"]):
    ch["pin"] = pinof(ch); sa.append(ch[ch.pin.isin(P.index)])
S = pd.concat(sa)
S["date"] = pd.to_datetime(S.DocumentDate, format="%m/%d/%Y", errors="coerce"); S["price"] = pd.to_numeric(S.SalePrice, errors="coerce").fillna(0)
S["multi"] = S.ExciseTaxNbr.map(S.ExciseTaxNbr.value_counts()) > 1
S["arms"] = (~S.multi) & (S.price >= 100_000) & S.SaleInstrument.str.strip().isin(["2", "3"]) & (S.SaleReason.str.strip() == "1")
last_arm = S[S.arms].sort_values("date").groupby("pin").last()
last_any = S[S.price > 0].sort_values("date").groupby("pin").last()
last_xfer = S.sort_values("date").groupby("pin").last()
P = P.join(pd.DataFrame({"arm_date": last_arm.date, "arm_price": last_arm.price}))
P = P.join(pd.DataFrame({"xfer_date": last_xfer.date, "xfer_price": last_xfer.price}))
P.to_pickle(OUT + "parcels.pkl")
cal = S[S.arms & (S.date >= "2024-07-01") & (S.PrincipalUse.str.strip() == "6")].copy()
cal = cal.join(P[["lat", "lng", "mi", "zone", "lot", "nb", "units", "sf", "bsmt", "bsmt_fin", "beds", "baths", "yb", "yr_reno", "cond", "grade", "av_land", "av_imps", "addr"]], on="pin")
cal.to_pickle(OUT + "sales.pkl")
print("saved", len(P), "parcels;", len(cal), "arm's-length residential sales since 2024-07", flush=True)
print(P[P.zone.str.startswith("NR", na=False)].shape[0], "NR parcels;", P[(P.zone.str.startswith("NR", na=False)) & (P.lot >= 7000)].shape[0], "NR with lot >= 7,000")
