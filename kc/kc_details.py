"""Per-property detail files for the map's Zillow/Redfin-style property card.
Covers every countywide project parcel plus every Shoreline parcel. Writes data/kc/details/<cx>_<cy>.json
(cells of 0.04 deg by parcel centroid; the page tries the clicked cell and its neighbours) and data/kc/details/comps.json
(all new-construction sales 2017+ for client-side comparables). No individual names are written: sales keep only
whether each side was a company. Run with cwd = kit dir."""
import json, math, os, re
from collections import defaultdict
import numpy as np, pandas as pd, requests

SRC, K = "data/kc_assessor/csv/", "data/kc/"
OUT = K + "details/"
os.makedirs(OUT, exist_ok=True)
CELL = 0.04
R = lambda f, **kw: pd.read_csv(SRC + f, dtype=str, encoding="latin-1", **kw)
pin = lambda df: df.Major.str.strip().str.zfill(6) + df.Minor.str.strip().str.zfill(4)
lk = R("EXTR_LookUp.csv"); lk.columns = ["t", "i", "d"]; lk = lk.apply(lambda c: c.str.strip())
LU = {(t, i): d for t, i, d in zip(lk.t, lk.i, lk.d)}
lu = lambda t, v: LU.get((str(t), str(v).strip()), "") if pd.notna(v) and str(v).strip() not in ("", "0") else ""
ENT = re.compile(r"\b(LLC|L L C|INC|CORP|CO|COMPANY|LP|LLP|LTD|TRUST|HOMES?|BUILDERS?|CONSTRUCTION|DEVELOPMENT|INVESTMENTS?|PROPERTIES|"
                 r"PARTNERS|HOLDINGS|BANK|MORTGAGE|ASSOCIATION|CITY OF|COUNTY|STATE OF|HOUSING|CHURCH|SCHOOL|GROUP|VENTURES|CAPITAL)\b")
is_ent = lambda n: bool(ENT.search(str(n).upper()))


def enc_num(v):
    return None if pd.isna(v) else (int(v) if float(v).is_integer() else float(v))


# ---------- which parcels, and where ----------
pr = pd.read_csv(K + "kc_projects.csv", usecols=["pins", "jurisdiction"])
geo = json.load(open(K + "kc_geo.json"))
loc = {}
for p, g in geo.items(): loc[p] = tuple(g["c"])
SH = "https://gis.shorelinewa.gov/server/rest/services/PublicFacing/PropertyInformation/MapServer/5/query"
sh_vals = {}
off = 0
while True:
    j = requests.get(SH, params={"where": "1=1", "outFields": "PIN,APPRLNDVAL,APPR_IMPR", "returnGeometry": "false",
                                 "resultOffset": off, "resultRecordCount": 2000, "f": "json"}, timeout=120).json()
    fs = j.get("features", [])
    for f in fs:
        a = f["attributes"]
        if a.get("PIN"): sh_vals[a["PIN"]] = [a.get("APPRLNDVAL"), a.get("APPR_IMPR")]
    off += len(fs)
    if len(fs) < 2000 and not j.get("exceededTransferLimit"): break
print("shoreline values", len(sh_vals), flush=True)


def dec(r):
    x, y = r[0], r[1]; pts = [(x, y)]
    for i in range(2, len(r), 2): x += r[i]; y += r[i + 1]; pts.append((x, y))
    return pts


for f in json.load(open("data/layers/parcels.json"))["f"]:
    p = f["a"][0]
    if not p or p in loc: continue
    pts = [q for r in f["r"] for q in dec(r)]
    xs = [a for a, _ in pts]; ys = [b for _, b in pts]
    loc[p] = ((min(xs) + max(xs)) / 2e6, (min(ys) + max(ys)) / 2e6)
# drive-for-dollars parcels (kc_d4d.py) get property cards too
if os.path.exists("data/drive_for_dollars/d4d_sites.json"):
    for s in json.load(open("data/drive_for_dollars/d4d_sites.json", encoding="utf-8"))["sites"]:
        loc.setdefault(s["pin"], (s["lng"], s["lat"]))
pins = set(loc)
print("parcels", len(pins), flush=True)

# ---------- parcel facts ----------
VIEWS = ["MtRainier", "Olympics", "Cascades", "Territorial", "SeattleSkyline", "PugetSound", "LakeWashington", "LakeSammamish",
         "SmallLakeRiverCreek", "OtherView"]
VNAME = {"MtRainier": "Mt Rainier", "SeattleSkyline": "Seattle skyline", "PugetSound": "Puget Sound", "LakeWashington": "Lake Washington",
         "LakeSammamish": "Lake Sammamish", "SmallLakeRiverCreek": "Lake / river / creek", "OtherView": "Other"}
facts = {}
for ch in R("EXTR_Parcel.csv", chunksize=200_000):
    ch["pin"] = pin(ch); ch = ch[ch.pin.isin(pins)]
    for _, r in ch.iterrows():
        views = {VNAME.get(v, v): lu(58, r[v]) for v in VIEWS if lu(58, r[v])}
        site = {k: v for k, v in {
            "Water": lu(56, r.WaterSystem), "Sewer": lu(57, r.SewerSystem), "Access": lu(55, r.Access), "Street": lu(60, r.StreetSurface),
            "Topography": "Yes" if str(r.Topography).strip() not in ("0", "", "nan") else "", "Restrictive size/shape": lu(90, r.RestrictiveSzShape) and "Yes",
            "Unusable": f"{r.PcntUnusable}%" if str(r.PcntUnusable).strip() not in ("0", "", "nan") else "",
            "Traffic noise": lu(95, r.TrafficNoise), "Airport noise": lu(95, r.AirportNoise), "Power lines": "Yes" if r.PowerLines == "Y" else "",
            "Other nuisances": "Yes" if r.OtherNuisances == "Y" else "", "Historic": lu(67, r.HistoricSite),
            "Adjacent greenbelt": "Yes" if r.AdjacentGreenbelt == "Y" else "", "Adjacent golf fairway": "Yes" if r.AdjacentGolfFairway == "Y" else "",
            "Waterfront": lu(50, r.WfntLocation), "Waterfront footage": r.WfntFootage if str(r.WfntFootage).strip() not in ("0", "", "nan") else "",
            "Bank": lu(52, r.WfntBank), "Easements": "Yes" if str(r.get("Easements", "N")) == "Y" else "",
            "Wetland": "Yes" if r.get("Wetland") == "Y" else "", "Stream": "Yes" if r.get("Stream") == "Y" else "",
            "Steep slope hazard": "Yes" if r.get("SteepSlopeHazard") == "Y" else "", "Landslide hazard": "Yes" if r.get("LandslideHazard") == "Y" else "",
            "Seismic hazard": "Yes" if r.get("SeismicHazard") == "Y" else "", "Erosion hazard": "Yes" if r.get("ErosionHazard") == "Y" else "",
        }.items() if v}
        facts[r.pin] = {"j": str(r.DistrictName).strip().title(), "z": str(r.CurrentZoning).strip(), "use": lu(102, r.PresentUse),
                        "lot": enc_num(pd.to_numeric(r.SqFtLot, errors="coerce")), "plat": " ".join(x for x in [str(r.PlatName).strip(),
                        f"Lot {str(r.PlatLot).strip()}" if str(r.PlatLot).strip() else "", f"Block {str(r.PlatBlock).strip()}" if str(r.PlatBlock).strip() else ""] if x and x != "nan"),
                        "str": f"{r.QuarterSection}-{r.Section}-{r.Township}-{r.Range}", "levy": str(r.LevyCode).strip(),
                        "hbu": [lu(103, r.HBUAsIfVacant), lu(104, r.HBUAsImproved)], "type": {"R": "Residential", "C": "Commercial", "K": "Condominium"}.get(str(r.PropType).strip(), ""),
                        "views": views, "site": site}
print("facts", len(facts), flush=True)

# ---------- buildings ----------
bl = defaultdict(list)
for ch in R("EXTR_ResBldg.csv", chunksize=200_000):
    ch["pin"] = pin(ch); ch = ch[ch.pin.isin(pins)]
    for _, r in ch.iterrows():
        n = lambda c: enc_num(pd.to_numeric(r[c], errors="coerce"))
        bl[r.pin].append({"no": n("BldgNbr"), "addr": re.sub(r"\s+", " ", str(r.Address)).strip(), "units": n("NbrLivingUnits"), "stories": n("Stories"),
                          "grade": lu(82, r.BldgGrade), "cond": lu(83, r.Condition), "sqft": n("SqFtTotLiving"), "f1": n("SqFt1stFloor"),
                          "fh": n("SqFtHalfFloor"), "f2": n("SqFt2ndFloor"), "fu": n("SqFtUpperFloor"), "bsmt": n("SqFtTotBasement"),
                          "fbsmt": n("SqFtFinBasement"), "gar_att": n("SqFtGarageAttached"), "gar_bsmt": n("SqFtGarageBasement"),
                          "porch_open": n("SqFtOpenPorch"), "porch_encl": n("SqFtEnclosedPorch"), "deck": n("SqFtDeck"), "heat": lu(108, r.HeatSystem),
                          "fuel": lu(84, r.HeatSource), "beds": n("Bedrooms"), "bf": n("BathFullCount"), "b34": n("Bath3qtrCount"), "bh": n("BathHalfCount"),
                          "fp": sum(x or 0 for x in [n("FpSingleStory"), n("FpMultiStory"), n("FpFreestanding"), n("FpAdditional")]),
                          "yb": n("YrBuilt"), "yr": n("YrRenovated"), "daylight": str(r.DaylightBasement).strip() == "Y", "brick": n("BrickStone"),
                          "complete": n("PcntComplete")})
print("buildings", sum(len(v) for v in bl.values()), flush=True)

# ---------- sales (all years, no names) ----------
sales = defaultdict(list)
cols = ["Major", "Minor", "DocumentDate", "SalePrice", "SellerName", "BuyerName", "SaleInstrument", "SaleReason", "PropertyType", "SaleWarning"]
for ch in pd.read_csv(SRC + "EXTR_RPSale.csv", dtype=str, encoding="latin-1", usecols=cols, chunksize=500_000):
    ch["pin"] = pin(ch); ch = ch[ch.pin.isin(pins)]
    for _, r in ch.iterrows():
        d = pd.to_datetime(r.DocumentDate, format="%m/%d/%Y", errors="coerce")
        if pd.isna(d): continue
        pr_ = enc_num(pd.to_numeric(r.SalePrice, errors="coerce")) or 0
        sales[r.pin].append([d.strftime("%Y-%m-%d"), pr_, lu(6, r.SaleInstrument), lu(5, r.SaleReason), lu(1, r.PropertyType),
                             1 if is_ent(r.SellerName) else 0, 1 if is_ent(r.BuyerName) else 0])
for v in sales.values(): v.sort(reverse=True)
print("sales", sum(len(v) for v in sales.values()), flush=True)

# ---------- permits ----------
ph = R("EXTR_PermitHistory_V.csv"); ph["pin"] = pin(ph); ph = ph[ph.pin.isin(pins)]
det = R("EXTR_PermitDetailHistory_V.csv")
det = det[det.PermitItem == "12"].drop_duplicates("PermitNbr").set_index("PermitNbr").ItemValue.str.replace("&amp;", "&").str.strip(" ,")
perm = defaultdict(list)
for _, r in ph.iterrows():
    perm[r.pin].append([r.PermitNbr, str(r.PermitType).strip(), str(r.IssueDate)[:10], enc_num(pd.to_numeric(r.PermitVal, errors="coerce")),
                        str(r.PermitStatus).strip(), det.get(r.PermitNbr, "")])
for v in perm.values(): v.sort(key=lambda x: x[2], reverse=True)
print("permits", sum(len(v) for v in perm.values()), flush=True)

# ---------- assessed values (EXTR_RPAcct_NoName: no taxpayer names; mailing address columns are not read) ----------
val = {}
for ch in R("EXTR_RPAcct_NoName.csv", usecols=["Major", "Minor", "BillYr", "TaxStat", "NewConstructionFlag", "ApprLandVal", "ApprImpsVal",
                                              "TaxableLandVal", "TaxableImpsVal"], chunksize=300_000):
    ch["pin"] = pin(ch); ch = ch[ch.pin.isin(pins)]
    for _, r in ch.iterrows():
        n = lambda c: enc_num(pd.to_numeric(r[c], errors="coerce")) or 0
        v = val.setdefault(r.pin, {"yr": str(r.BillYr).strip(), "land": 0, "imps": 0, "tland": 0, "timps": 0, "stat": str(r.TaxStat).strip(),
                                   "newc": str(r.NewConstructionFlag).strip() == "Y"})
        v["land"] += n("ApprLandVal"); v["imps"] += n("ApprImpsVal"); v["tland"] += n("TaxableLandVal"); v["timps"] += n("TaxableImpsVal")
print("assessed values", len(val), flush=True)

# ---------- write cells ----------
cells = defaultdict(dict)
for p in pins:
    x, y = loc[p]
    rec = facts.get(p, {}).copy()
    if bl.get(p): rec["b"] = sorted(bl[p], key=lambda b: b["no"] or 0)
    if sales.get(p): rec["s"] = sales[p]
    if perm.get(p): rec["p"] = perm[p]
    if p in val: rec["av"] = val[p]
    elif p in sh_vals: rec["val"] = sh_vals[p]
    cells[f"{math.floor(x / CELL)}_{math.floor(y / CELL)}"][p] = rec
for k, v in cells.items():
    json.dump(v, open(OUT + f"{k}.json", "w"), separators=(",", ":"))
# comps: every new-construction sale 2017+ countywide (incl. Shoreline)
nb = pd.read_csv(K + "kc_newbuild.csv", dtype={"pin": str})
nb = nb[nb.sale_psf.notna()]
CAT = {"Detached house": 0, "Townhome / small-lot": 1, "Duplex / multi-unit bldg": 2, "Multiple homes on parcel": 3}
comps = [[round(geo[p]["c"][0] * 1e5), round(geo[p]["c"][1] * 1e5), int(pr_ / 1000), int(ps), int(sq), str(d)[:7], CAT.get(c, 0), int(yb), a.strip() if isinstance(a, str) else ""]
         for p, pr_, ps, sq, d, c, yb, a in zip(nb.pin, nb.sale_price, nb.sale_psf, nb.sqft, nb.sale_date, nb["product"], nb.yr_built, nb.address)
         if p in geo]
json.dump(comps, open(OUT + "comps.json", "w"), separators=(",", ":"))
sizes = sorted(os.path.getsize(OUT + f) for f in os.listdir(OUT))
print("cells", len(cells), "| files", len(sizes), "| total MB", round(sum(sizes) / 1048576, 1), "| largest MB", round(sizes[-1] / 1048576, 2),
      "| comps", len(comps), flush=True)
