"""Property cards and search index for EVERY King County parcel (replaces the project/Shoreline-only kc_details + kc_pack_details).
  python kc/kc_county_details.py      (cwd = kit dir; after kc_county_parcels.py and kc_comps.py; ~20-30 min, low memory)
Inputs: data/kc/county_parcels/*.json (address, ZIP, city, outline), Assessor extracts in data/kc_assessor/csv/.
Outputs in data/kc/county_out/ (publish next to the page):
  c/<cx>_<cy>.gz.txt   one gzip file per 0.08 deg cell: {pin: packed record} (same packed layout as kc_pack_details, plus
                        a = address, zp = ZIP, ct = city, g = outline [lng6, lat6, dlng, dlat, ...])
  x/<n>.gz.txt         countywide search index, columnar (see INDEX_COLS)
  c/dict.json           shared word table + building column order;  comps.json is copied from data/kc/details_packed/
Files are staged per cell on disk so memory stays flat. No individual names are written: sales keep only whether each side
was a company; EXTR_RPAcct_NoName has no taxpayer names and its mailing-address columns are not read (RCW 42.56.070(9))."""
import base64, glob, gzip, json, math, os, re, shutil, sys
from collections import defaultdict
import pandas as pd

SRC, OUT = "data/kc_assessor/csv/", "data/kc/county_out/"
STG = "data/kc/county_stage/"
CELL = 0.08
ASSEMBLE = "--assemble" in sys.argv  # reuse data/kc/county_stage/ from an earlier run
if not ASSEMBLE: shutil.rmtree(STG, ignore_errors=True)
for d in ("c", "x"): shutil.rmtree(OUT + d, ignore_errors=True)   # only its own folders: s/, t/, m/ and r/ live here too
for d in (STG, OUT + "c", OUT + "x"): os.makedirs(d, exist_ok=True)
R = lambda f, **kw: pd.read_csv(SRC + f, dtype=str, encoding="latin-1", **kw)
pinof = lambda df: df.Major.str.strip().str.zfill(6) + df.Minor.str.strip().str.zfill(4)
lk = R("EXTR_LookUp.csv"); lk.columns = ["t", "i", "d"]; lk = lk.apply(lambda c: c.str.strip())
LU = {(t, i): d for t, i, d in zip(lk.t, lk.i, lk.d)}
lu = lambda t, v: LU.get((str(t), str(v).strip()), "") if isinstance(v, str) and v.strip() not in ("", "0") else ""
ENT = re.compile(r"\b(LLC|L L C|INC|CORP|CO|COMPANY|LP|LLP|LTD|TRUST|HOMES?|BUILDERS?|CONSTRUCTION|DEVELOPMENT|INVESTMENTS?|PROPERTIES|"
                 r"PARTNERS|HOLDINGS|BANK|MORTGAGE|ASSOCIATION|CITY OF|COUNTY|STATE OF|HOUSING|CHURCH|SCHOOL|GROUP|VENTURES|CAPITAL)\b")
is_ent = lambda n: 1 if isinstance(n, str) and ENT.search(n.upper()) else 0
blank = lambda v: not isinstance(v, str) or v.strip() in ("", "0", "nan")


def num(v):
    try: f = float(v)
    except (TypeError, ValueError): return None
    if math.isnan(f): return None
    return int(f) if f.is_integer() else f


def stage(name, rows):
    """rows: iterable of (cell, json-able); appended to STG/name/cell.jsonl"""
    if ASSEMBLE: return
    by = defaultdict(list)
    for c, o in rows: by[c].append(json.dumps(o, separators=(",", ":")))
    os.makedirs(STG + name, exist_ok=True)
    for c, ls in by.items():
        with open(f"{STG}{name}/{c}.jsonl", "a", encoding="utf-8") as f: f.write("\n".join(ls) + "\n")


def centroid(ring):
    a = cx = cy = 0.0
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        k = x0 * y1 - x1 * y0; a += k; cx += (x0 + x1) * k; cy += (y0 + y1) * k
    if abs(a) < 1e-14:
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]; return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    return cx / (3 * a), cy / (3 * a)


# ---------- 0. parcels: location, address, outline ----------
CELLOF = {}
rows = []
for fn in sorted(glob.glob("data/kc/county_parcels/*.json"), key=lambda f: int(os.path.basename(f)[:-5])):
    for pin, addr, zp, city, ring in json.load(open(fn)):
        if not pin or pin in CELLOF or len(ring) < 3: continue
        x, y = centroid(ring)
        c = f"{math.floor(x / CELL)}_{math.floor(y / CELL)}"
        CELLOF[pin] = c
        q = [round(ring[0][0] * 1e6), round(ring[0][1] * 1e6)]
        for (a0, b0), (a1, b1) in zip(ring, ring[1:]):
            q += [round(a1 * 1e6) - round(a0 * 1e6), round(b1 * 1e6) - round(b0 * 1e6)]
        rows.append((c, [pin, re.sub(r"\s+", " ", addr), zp, city.title(), round(x * 1e5), round(y * 1e5), q]))
    if len(rows) > 50_000: stage("loc", rows); rows = []
stage("loc", rows); rows = []
print("parcels", len(CELLOF), "cells", len(set(CELLOF.values())), flush=True)
PINSET = set(CELLOF)
known = lambda df: df[df.pin.isin(PINSET)]

if not ASSEMBLE:
    # ---------- 1. parcel facts ----------
    VIEWS = ["MtRainier", "Olympics", "Cascades", "Territorial", "SeattleSkyline", "PugetSound", "LakeWashington", "LakeSammamish",
             "SmallLakeRiverCreek", "OtherView"]
    VNAME = {"MtRainier": "Mt Rainier", "SeattleSkyline": "Seattle skyline", "PugetSound": "Puget Sound", "LakeWashington": "Lake Washington",
             "LakeSammamish": "Lake Sammamish", "SmallLakeRiverCreek": "Lake / river / creek", "OtherView": "Other"}
    for ch in R("EXTR_Parcel.csv", chunksize=100_000):
        ch["pin"] = pinof(ch); ch = known(ch); out = []
        for r in ch.to_dict("records"):
            g = r.get
            views = {VNAME.get(v, v): lu(58, g(v)) for v in VIEWS if lu(58, g(v))}
            site = {k: v for k, v in {
                "Water": lu(56, g("WaterSystem")), "Sewer": lu(57, g("SewerSystem")), "Access": lu(55, g("Access")), "Street": lu(60, g("StreetSurface")),
                "Topography": "" if blank(g("Topography")) else "Yes", "Restrictive size/shape": lu(90, g("RestrictiveSzShape")) and "Yes",
                "Unusable": "" if blank(g("PcntUnusable")) else f"{g('PcntUnusable').strip()}%",
                "Traffic noise": lu(95, g("TrafficNoise")), "Airport noise": lu(95, g("AirportNoise")), "Power lines": "Yes" if g("PowerLines") == "Y" else "",
                "Other nuisances": "Yes" if g("OtherNuisances") == "Y" else "", "Historic": lu(67, g("HistoricSite")),
                "Adjacent greenbelt": "Yes" if g("AdjacentGreenbelt") == "Y" else "", "Adjacent golf fairway": "Yes" if g("AdjacentGolfFairway") == "Y" else "",
                "Waterfront": lu(50, g("WfntLocation")), "Waterfront footage": "" if blank(g("WfntFootage")) else g("WfntFootage").strip(),
                "Bank": lu(52, g("WfntBank")), "Easements": "Yes" if g("Easements") == "Y" else "",
                "Wetland": "Yes" if g("Wetland") == "Y" else "", "Stream": "Yes" if g("Stream") == "Y" else "",
                "Steep slope hazard": "Yes" if g("SteepSlopeHazard") == "Y" else "", "Landslide hazard": "Yes" if g("LandslideHazard") == "Y" else "",
                "Seismic hazard": "Yes" if g("SeismicHazard") == "Y" else "", "Erosion hazard": "Yes" if g("ErosionHazard") == "Y" else "",
            }.items() if v}
            s = lambda c: (g(c) or "").strip() if isinstance(g(c), str) else ""
            plat = " ".join(x for x in [s("PlatName"), f"Lot {s('PlatLot')}" if s("PlatLot") else "", f"Block {s('PlatBlock')}" if s("PlatBlock") else ""] if x)
            out.append((CELLOF[r["pin"]], [r["pin"], {"j": s("DistrictName").title(), "z": s("CurrentZoning"), "use": lu(102, g("PresentUse")),
                        "lot": num(g("SqFtLot")), "plat": plat, "str": f"{s('QuarterSection')}-{s('Section')}-{s('Township')}-{s('Range')}",
                        "levy": s("LevyCode"), "hbu": [lu(103, g("HBUAsIfVacant")), lu(104, g("HBUAsImproved"))],
                        "type": {"R": "Residential", "C": "Commercial", "K": "Condominium"}.get(s("PropType"), ""), "views": views, "site": site}]))
        stage("fact", out)
    print("facts staged", flush=True)

    # ---------- 2. residential buildings ----------
    for ch in R("EXTR_ResBldg.csv", chunksize=100_000):
        ch["pin"] = pinof(ch); ch = known(ch); out = []
        for r in ch.to_dict("records"):
            n = lambda c: num(r.get(c))
            out.append((CELLOF[r["pin"]], [r["pin"], [n("BldgNbr"), re.sub(r"\s+", " ", str(r.get("Address") or "")).strip(), n("NbrLivingUnits"),
                        n("Stories"), lu(82, r.get("BldgGrade")), lu(83, r.get("Condition")), n("SqFtTotLiving"), n("SqFt1stFloor"), n("SqFtHalfFloor"),
                        n("SqFt2ndFloor"), n("SqFtUpperFloor"), n("SqFtTotBasement"), n("SqFtFinBasement"), n("SqFtGarageAttached"),
                        n("SqFtGarageBasement"), n("SqFtOpenPorch"), n("SqFtEnclosedPorch"), n("SqFtDeck"), lu(108, r.get("HeatSystem")),
                        lu(84, r.get("HeatSource")), n("Bedrooms"), n("BathFullCount"), n("Bath3qtrCount"), n("BathHalfCount"),
                        sum(x or 0 for x in [n("FpSingleStory"), n("FpMultiStory"), n("FpFreestanding"), n("FpAdditional")]),
                        n("YrBuilt"), n("YrRenovated"), 1 if str(r.get("DaylightBasement")).strip() == "Y" else 0, n("BrickStone"), n("PcntComplete"),
                        num(r.get("Condition"))]]))
        stage("bldg", out)
    print("buildings staged", flush=True)

    # ---------- 3. sales (no names) ----------
    cols = ["Major", "Minor", "DocumentDate", "SalePrice", "SellerName", "BuyerName", "SaleInstrument", "SaleReason", "PropertyType"]
    PEOPLE = set()      # individual buyers and sellers, kept in memory only: a permit description that is just one of these is left out
    for ch in pd.read_csv(SRC + "EXTR_RPSale.csv", dtype=str, encoding="latin-1", usecols=cols, chunksize=300_000):
        for n in pd.concat([ch.SellerName, ch.BuyerName]).dropna().unique():
            n = " ".join(n.upper().split())
            if len(n) >= 8 and " " in n and not ENT.search(n) and not re.search(r"\d", n): PEOPLE.add(n)
        ch["pin"] = pinof(ch); ch = known(ch)
        d = pd.to_datetime(ch.DocumentDate, format="%m/%d/%Y", errors="coerce").dt.strftime("%Y-%m-%d")
        pr = pd.to_numeric(ch.SalePrice, errors="coerce").fillna(0).astype("int64")
        stage("sale", ((CELLOF[p], [p, [dd, int(v), lu(6, i), lu(5, rs), lu(1, pt), is_ent(sn), is_ent(bn)]])
                       for p, dd, v, i, rs, pt, sn, bn in zip(ch.pin, d, pr, ch.SaleInstrument, ch.SaleReason, ch.PropertyType, ch.SellerName, ch.BuyerName)
                       if isinstance(dd, str)))
    print("sales staged", flush=True)

    # ---------- 4. permits ----------
    det = R("EXTR_PermitDetailHistory_V.csv")
    det = det[det.PermitItem == "12"].drop_duplicates("PermitNbr").set_index("PermitNbr").ItemValue.str.replace("&amp;", "&").str.strip(" ,").to_dict()
    pdesc = lambda d: "" if isinstance(d, str) and " ".join(d.upper().split()) in PEOPLE else d
    for ch in R("EXTR_PermitHistory_V.csv", chunksize=200_000):
        ch["pin"] = pinof(ch); ch = known(ch)
        stage("perm", ((CELLOF[p], [p, [nb, str(t).strip(), str(dt)[:10], num(v), str(st).strip(), pdesc(det.get(nb, ""))]])
                       for p, nb, t, dt, v, st in zip(ch.pin, ch.PermitNbr, ch.PermitType, ch.IssueDate, ch.PermitVal, ch.PermitStatus)))
    del det, PEOPLE
    print("permits staged", flush=True)

    # ---------- 5. assessed values (latest bill year per account, summed per parcel) ----------
    vc = ["Major", "Minor", "BillYr", "TaxStat", "NewConstructionFlag", "ApprLandVal", "ApprImpsVal", "TaxableLandVal", "TaxableImpsVal"]
    for ch in R("EXTR_RPAcct_NoName.csv", usecols=vc, chunksize=300_000):
        ch["pin"] = pinof(ch); ch = known(ch)
        stage("val", ((CELLOF[p], [p, [str(y).strip(), num(a) or 0, num(b) or 0, num(c) or 0, num(d) or 0, str(s).strip(), 1 if str(n).strip() == "Y" else 0]])
                      for p, y, s, n, a, b, c, d in zip(ch.pin, ch.BillYr, ch.TaxStat, ch.NewConstructionFlag, ch.ApprLandVal, ch.ApprImpsVal,
                                                        ch.TaxableLandVal, ch.TaxableImpsVal)))
    print("values staged", flush=True)

# ---------- assemble cells ----------
BCOLS = ["no", "addr", "units", "stories", "grade", "cond", "sqft", "f1", "fh", "f2", "fu", "bsmt", "fbsmt", "gar_att", "gar_bsmt",
         "porch_open", "porch_encl", "deck", "heat", "fuel", "beds", "bf", "b34", "bh", "fp", "yb", "yr", "daylight", "brick", "complete"]
WORDS = {}


def w(s):
    if not isinstance(s, str) or s == "": return s
    if s not in WORDS: WORDS[s] = len(WORDS)
    return WORDS[s]


def clean(o):
    """staged lines may hold NaN (blank CSV cells read as float); JSON has no NaN, so they become null / empty"""
    if isinstance(o, float) and math.isnan(o): return None
    if isinstance(o, list): return [clean(x) for x in o]
    if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
    return "" if o == "nan" else o


def load(name, c):
    fn = f"{STG}{name}/{c}.jsonl"
    if not os.path.exists(fn): return {}
    out = defaultdict(list)
    for l in open(fn, encoding="utf-8"):
        o = clean(json.loads(l))
        if name == "loc": out[o[0]].append(o)
        else: out[o[0]].append(o[1])
    return out


# search index: one row per parcel, columnar. Words (city, zoning, use, jurisdiction) are indexes into x/words.json
INDEX_COLS = ["pin", "x", "y", "a", "zp", "ct", "j", "z", "u", "t", "lot", "yb", "sq", "bd", "ba4", "un", "nb", "gr", "cd", "lv", "iv",
              "sd", "sp", "fl"]
FLAGS = {"view": 1, "waterfront": 2, "slope": 4, "wetland": 8, "power": 16, "newc": 32, "exempt": 128}
XW = {}
xw = lambda s: XW.setdefault(s, len(XW)) if s else -1
IDXF = open(STG + "index.jsonl", "w", encoding="utf-8")
sizes = []
for c in sorted({v for v in CELLOF.values()}):
    loc, fact, bldg, sale, perm, val = (load(n, c) for n in ("loc", "fact", "bldg", "sale", "perm", "val"))
    out = {}
    for p, [L] in ((p, v[:1]) for p, v in loc.items()):
        _, addr, zp, city, x5, y5, ring = L
        f = (fact.get(p) or [{}])[0]
        q = {"a": addr, "zp": zp, "ct": w(city), "g": ring}
        for k in ("j", "z", "use", "type"):
            if f.get(k): q[k] = w(f[k])
        for k in ("str", "levy", "lot", "plat"):
            if f.get(k): q[k] = f[k]
        if any(f.get("hbu", [])): q["hbu"] = [w(x) for x in f["hbu"]]
        if f.get("views"): q["v"] = [[w(k), w(v)] for k, v in f["views"].items()]
        if f.get("site"): q["si"] = [[w(k), w(v)] for k, v in f["site"].items()]
        B = sorted(bldg.get(p, []), key=lambda b: b[0] or 0)
        if B: q["b"] = [[w(v) if BCOLS[i] in ("grade", "cond", "heat", "fuel") else v for i, v in enumerate(b[:30])] for b in B]
        S = sorted(sale.get(p, []), reverse=True)
        if S: q["s"] = [[s[0], s[1], w(s[2]), w(s[3]), w(s[4]), s[5], s[6]] for s in S]
        P = sorted(perm.get(p, []), key=lambda x: x[2], reverse=True)
        if P: q["p"] = [[x[0], w(x[1]), x[2], x[3], w(x[4]), x[5]] for x in P]
        V = val.get(p)
        if V:
            yr = max(v[0] for v in V); V = [v for v in V if v[0] == yr]
            q["av"] = [yr, sum(v[1] for v in V), sum(v[2] for v in V), sum(v[3] for v in V), sum(v[4] for v in V), V[0][5], max(v[6] for v in V)]
        out[p] = q
        # index row
        site = f.get("site", {})
        last = next((s for s in S if s[1] > 1000), None)
        main = max(B, key=lambda b: b[6] or 0) if B else None
        gr = int(re.match(r"\d+", main[4]).group()) if main and main[4] and re.match(r"\d+", main[4]) else None
        fl = (1 if f.get("views") else 0) | (2 if site.get("Waterfront") else 0) | (4 if site.get("Steep slope hazard") or site.get("Landslide hazard") else 0) \
            | (8 if site.get("Wetland") or site.get("Stream") else 0) | (16 if site.get("Power lines") else 0) | (32 if q.get("av") and q["av"][6] else 0) \
            | (128 if q.get("av") and q["av"][5] == "X" else 0)
        row = {"pin": p, "x": x5, "y": y5, "a": addr, "zp": zp, "ct": xw(city), "j": xw(f.get("j", "")), "z": xw(f.get("z", "")),
               "u": xw(f.get("use", "")), "t": {"Residential": 1, "Commercial": 2, "Condominium": 3}.get(f.get("type"), 0), "lot": f.get("lot"),
               "yb": max((b[25] or 0) for b in B) or None if B else None, "sq": sum(b[6] or 0 for b in B) or None,
               "bd": sum(b[20] or 0 for b in B) or None, "ba4": sum(4 * (b[21] or 0) + 3 * (b[22] or 0) + 2 * (b[23] or 0) for b in B) or None,
               "un": sum(b[2] or 0 for b in B) or None, "nb": len(B), "gr": gr, "cd": main[30] if main else None,
               "lv": q["av"][1] if V else None, "iv": q["av"][2] if V else None,
               "sd": int(last[0][:4] + last[0][5:7]) if last else None, "sp": last[1] if last else None, "fl": fl}
        IDXF.write(json.dumps([row[k] for k in INDEX_COLS], separators=(",", ":")) + "\n")
    raw = json.dumps(out, separators=(",", ":"), allow_nan=False).encode()
    # gzip, then base64 text: the artifact host serves only web file types (.txt), the page decodes and unzips
    open(f"{OUT}c/{c}.gz.txt", "w").write(base64.b64encode(gzip.compress(raw, 9)).decode())
    sizes.append((os.path.getsize(f"{OUT}c/{c}.gz.txt"), len(raw), c, len(out)))
json.dump({"words": list(WORDS), "bcols": BCOLS}, open(OUT + "c/dict.json", "w"), separators=(",", ":"))
shutil.copy("data/kc/details_packed/comps.json", OUT + "c/comps.json")
# index: split into parts of ~80k rows (rows are in cell order, so each part is a band of the county)
IDXF.close()
n, PART, buf, parts = 0, 80_000, [], 0


def flush(buf, i):
    part = {k: [r[j] for r in buf] for j, k in enumerate(INDEX_COLS)}
    open(f"{OUT}x/{i}.gz.txt", "w").write(base64.b64encode(gzip.compress(json.dumps(part, separators=(",", ":"), allow_nan=False).encode(), 9)).decode())


for l in open(STG + "index.jsonl", encoding="utf-8"):
    buf.append(json.loads(l)); n += 1
    if len(buf) == PART: flush(buf, parts); parts += 1; buf = []
if buf: flush(buf, parts); parts += 1
json.dump({"words": list(XW), "parts": parts, "rows": n, "cols": INDEX_COLS, "flags": FLAGS,
           "asof": os.environ.get("KC_ASOF", "October 2026")}, open(OUT + "x/meta.json", "w"), separators=(",", ":"))
gz = sum(s[0] for s in sizes)
xs = sum(os.path.getsize(f) for f in glob.glob(OUT + "x/*"))
print(f"cells {len(sizes)} | records {sum(s[3] for s in sizes)} | cells gz MB {gz / 1e6:.1f} (raw {sum(s[1] for s in sizes) / 1e6:.0f}) | "
      f"largest gz MB {max(sizes)[0] / 1e6:.2f} ({max(sizes)[2]}, {max(sizes)[3]} parcels) | index MB {xs / 1e6:.1f} | words {len(WORDS)}", flush=True)
shutil.rmtree(STG, ignore_errors=True)
