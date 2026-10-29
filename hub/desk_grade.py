"""Grade a whole list of lots (SOP 1 at scale): scope, a desk grade for every lot in seconds, then the full study for the best.

  python -m hub.desk_grade nr-sheet.csv                     (any CSV with a PIN column, such as a Google Sheet download)
  python -m hub.desk_grade nr-sheet.csv --study 0.80        (then the full study where offer B or C reaches 80% of market value, and
                                                             the vacant and thin-comps lots the desk cannot grade)
  python -m hub.desk_grade nr-sheet.csv --zips 98125,98133   (other ZIPs than config TARGET_ZIPS)
Scope first (config TARGET_ZIPS, SCOPE, CRITERIA): the target ZIPs, NR zoning, 7,000 sf up to 1 acre, no waterfront, one single-family
house or a vacant single-family lot, a house built before 2016 and up to 3,500 sf, likely price up to $1.5M, and none of the screen's
critical-area stops on the city and county maps (known slide; slope, slide, wetland or stream corridor on 25% of the lot; FEMA A or V
flood zone), checked for every lot from one download of each map. Lots outside it are listed with the reason and not graded.
Desk grade: the target list's model (kc/kc_target_score.py). Likely price = assessed x the ZIP's sale ratio; plans R renovate,
K renovate + backyard cottage, S keep the house on its own lot and sell the rest; max offer (A) = 70% x finished value - work. Market
value is the middle of the likely price and an as-is value from up to 8 similar nearby sales; offers B and C usually pay 4% (R, K) or
8% (S) more than A. Bands as the pipeline's (config GRADING): A the cash offer reaches 85% of market value, B offer B or C does,
C the best reaches 70%, D below; one letter off when the two values disagree by more than 35%; D for a market sale in the last 2 years.
Vacant lots get no desk grade (the desk model prices houses); the full study grades them.
The desk runs low on the best lots (2201 NE 120th St graded C on the desk and A in full), so the study line is a fit, not a letter:
every lot studied in full in October 2026 that graded A to C sat at 83% or more on the desk, every D at 77% or less.
--study screens those lots four at a time, runs comps, underwriting and the offer menu three at a time, and the pipeline's grade
replaces the desk one. Lots that grade A, B or C join the pipeline (source = the list's name); D lots stay in the grades file only. Writes data/hub/grades/<name>.csv (the graded lots, best
first), <name>_out_of_scope.csv and <name>.md (the summary). No owner or taxpayer names are read.
"""
import argparse, base64, datetime as dt, glob, gzip, json, math, os, re, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
import numpy as np, pandas as pd

from .config import CRITERIA as K, DATA, GRADING as G, HUB, KIT, SALE_RATIO_DEFAULT, SCOPE, TARGET_ZIPS, ZIP_SALE_RATIO

T = os.path.join(DATA, "kc", "target"); SRC = os.path.join(DATA, "kc_assessor", "csv"); OUT = os.path.join(HUB, "grades")
KX = math.cos(math.radians(47.68)) * 69.17
REHAB = {1: 120, 2: 95, 3: 65, 4: 30, 5: 15}; DADU_COST, DADU_ADD, PLAT = 900 * 260 + 60_000, 420_000, 60_000   # as kc_target_score.py
LIFT = {"R": 1.04, "K": 1.04, "S": 1.08}       # how much more offers B and C usually pay than A (the October 2026 offer menus)
LABEL = {"R": "Renovate", "K": "Renovate + backyard cottage", "S": "Split: keep the house, sell a lot"}
COND = {1: "Poor", 2: "Fair", 3: "Average", 4: "Good", 5: "Very good"}
ASSESSOR = "https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr="
today = dt.date.today
FRESH_DAYS = 3                                 # a study step younger than this is not redone when a run resumes


def k(v): return f"${v / 1000:,.0f}k"
def n(x, d=0): return d if pd.isna(x) else x          # Assessor blanks read as NaN, and NaN counts as true


# ---------- the lots ----------
def load(pins):
    P = pd.read_pickle(os.path.join(T, "parcels.pkl")).reindex(pins)
    fit = json.loads(gzip.decompress(base64.b64decode(open(os.path.join(DATA, "kc", "county_out", "s", "fit.gz.txt")).read())))
    P = P.join(pd.DataFrame({c: fit[c] for c in fit}).set_index("pin")[["cov", "pos", "gs", "gf", "gr", "cor", "aly", "sch", "bus", "lrt"]])
    pin = lambda d: d.Major.str.strip().str.zfill(6) + d.Minor.str.strip().str.zfill(4)
    want = set(pins); acct = []
    for ch in pd.read_csv(os.path.join(SRC, "EXTR_RPAcct_NoName.csv"), dtype=str, encoding="latin-1", chunksize=300_000,
                          usecols=["Major", "Minor", "BillYr", "ApprLandVal", "ApprImpsVal"]):
        ch["pin"] = pin(ch); acct.append(ch[ch.pin.isin(want)])
    V = pd.concat(acct)
    for c in ("BillYr", "ApprLandVal", "ApprImpsVal"): V[c] = pd.to_numeric(V[c], errors="coerce").fillna(0)
    V["tot"] = V.ApprLandVal + V.ApprImpsVal          # every tax account on the lot, latest year (as the target list reads it)
    V = V[V.BillYr == V.groupby("pin").BillYr.transform("max")].groupby("pin")[["ApprLandVal", "tot"]].sum()
    P["av"] = (P.av_land.fillna(0) + P.av_imps.fillna(0)); P.loc[V.index, "av"] = V.tot; P.loc[V.index, "av_land"] = V.ApprLandVal
    W = pd.read_csv(os.path.join(SRC, "EXTR_Parcel.csv"), dtype=str, encoding="latin-1",
                    usecols=["Major", "Minor", "WfntLocation", "WfntFootage", "TidelandShoreland"])
    W["pin"] = pin(W); W = W[W.pin.isin(want)].set_index("pin")
    num = lambda c: pd.to_numeric(W[c], errors="coerce").fillna(0)
    P["wf"] = ((num("WfntLocation") > 0) | (num("WfntFootage") > 0) | (num("TidelandShoreland") > 0)).reindex(P.index).fillna(False)
    return P


def out_of_scope(r, likely, zips):
    """(scope rule broken, detail) for the first rule the lot breaks, or None"""
    use = str(n(r.use, ""))
    if pd.isna(r.lot): return "not in the parcel data", "not in the King County parcel data"
    if r.zip not in zips: return "not a target ZIP", f"ZIP {r.zip}"
    if not str(r.zone).startswith("NR"): return "not NR zoning", f"zone {r.zone}"
    if r.lot < K["lot_min_sf"]: return "lot under 7,000 sf", f"lot {r.lot:,.0f} sf"
    if r.lot > SCOPE["lot_max_sf"]: return "lot over 1 acre", f"lot {r.lot:,.0f} sf"
    if n(r.wf, False) or "Houseboat" in use: return "waterfront", "waterfront (Assessor waterfront or shoreland record)"
    if n(r.taxstat, "") == "X" or re.search("Exempt|Church|School|Park|Utility", use): return "exempt or public", use or "tax exempt"
    if not (n(r.nb) == 0 and use.startswith("Vacant(Single")):
        if not (n(r.nb) == 1 and n(r.units) <= 1 and use.startswith("Single Family")):
            return "not one single-family house", f"{use or 'no use'}, {int(n(r.nb))} building(s), {int(n(r.units))} unit(s)"
        if n(r.yb) >= SCOPE["built_before"]: return "house built 2016 or later", f"built {int(r.yb)}: no work to add value"
        if n(r.sf) > SCOPE["house_sf_max"]: return "house over 3,500 sf", f"house {r.sf:,.0f} sf"
    eca = [x for x, v in (("steep slope", r.steep), ("landslide", r.slide), ("wetland", r.wet)) if n(v, False)]
    if eca: return "critical area", "Assessor record: " + ", ".join(eca)
    if likely > K["max_likely_price"]: return "likely price over $1.5M", f"likely price {k(likely)}"
    return None


# ---------- critical areas, for every lot at once ----------
CRITICAL = {"slide": ("sea_steep", "sea_pslide", "sea_kslide", "kc_landslide", "kc_steep"), "wet": ("sea_wetland", "sea_riparian", "kc_wetland"),
            "flood": ("fema_flood",)}


def bulk(layer, bb):
    """every shape of an area layer inside the box: a handful of downloads instead of one query per lot; cached as the per-lot queries"""
    import requests, time
    from .config import UA
    from .gis import CACHE_DAYS
    path = os.path.join(HUB, "cache", "bulk", f"{layer['key']}.json")
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < CACHE_DAYS * 86400: return json.load(open(path))
    page = requests.get(layer["url"], params={"f": "json"}, headers=UA, timeout=60).json().get("maxRecordCount") or 1000
    fema = layer["key"] == "fema_flood"
    if fema: page = 50                        # flood outlines are huge: small pages, simplified to about 5 m
    feats, off = [], 0
    while True:
        q = dict(f="json", geometry=",".join(map(str, bb)), geometryType="esriGeometryEnvelope", inSR=4326, outSR=4326, geometryPrecision=6,
                 spatialRel="esriSpatialRelIntersects", outFields="OBJECTID", returnGeometry="true", resultOffset=off, resultRecordCount=page)
        if fema: q.update(where="FLD_ZONE LIKE 'A%' OR FLD_ZONE LIKE 'V%'", maxAllowableOffset=0.00005)   # the zones the screen stops on
        for attempt in range(3):
            try: d = requests.get(layer["url"] + "/query", params=q, headers=UA, timeout=180).json(); break
            except ValueError:                # an HTML error page instead of JSON: wait and try again
                if attempt == 2: raise
                time.sleep(5 * (attempt + 1))
        if "error" in d: raise RuntimeError(f"{layer['key']}: {str(d['error'])[:200]}")
        fs = d.get("features", []); feats += [f["geometry"] for f in fs if f.get("geometry")]
        if not fs or (len(fs) < page and not d.get("exceededTransferLimit")): break
        off += len(fs); time.sleep(0.5)
    os.makedirs(os.path.dirname(path), exist_ok=True); json.dump(feats, open(path, "w"))
    return feats


def critical(pins, P):
    path = os.path.join(HUB, "cache", "bulk", "critical.json")      # reused while no map download is newer
    maps = [m for m in glob.glob(os.path.join(HUB, "cache", "bulk", "*.json")) if not m.endswith("critical.json")]
    done = json.load(open(path)) if os.path.exists(path) and all(os.path.getmtime(m) < os.path.getmtime(path) for m in maps) else {}
    todo = [p for p in pins if p not in done]
    if todo: done.update({p: "" for p in todo} | _critical(todo, P)); os.makedirs(os.path.dirname(path), exist_ok=True); json.dump(done, open(path, "w"))
    return {p: done[p] for p in pins if done.get(p)}


def _critical(pins, P):
    """the screen's critical-area stops (SOP 1) for many lots: a known slide, slope or slide hazard on 25% of the lot or more, wetland or
    stream corridor on 25% or more, or a FEMA A or V flood zone. Returns {pin: what was found} for the lots that stop."""
    from shapely.geometry import Polygon
    from shapely.strtree import STRtree
    from .config import LAYERS
    from .gis import Frame
    want = set(pins); rings = {}
    for f in glob.glob(os.path.join(DATA, "kc", "county_parcels", "*.json")):
        for r in json.load(open(f)):
            if r[0] in want and r[4]: rings[r[0]] = r[4]
    x = P.loc[list(rings)]
    bb = (x.lng.min() - .002, x.lat.min() - .002, x.lng.max() + .002, x.lat.max() + .002)
    fr = Frame([[(bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2]])
    lots = {}
    for pin, ring in rings.items():
        poly = Polygon([fr.xy(*q[:2]) for q in ring]); lots[pin] = poly if poly.is_valid else poly.buffer(0)
    L = {l["key"]: l for l in LAYERS}; share = {}
    for group, keys in CRITICAL.items():
        for key in keys:
            geoms = [g for g in (fr.geom(s, L[key].get("small_rings")) for s in bulk(L[key], bb)) if g is not None and not g.is_empty]
            print(f"  {key}: {len(geoms)} shapes", flush=True)
            if not geoms: continue
            tree = STRtree(geoms)
            for pin, lot in lots.items():
                near = tree.query(lot)
                if len(near) and lot.area:
                    s = sum(geoms[i].intersection(lot).area for i in near) / lot.area
                    if s > 0.001: share[(pin, key)] = min(1.0, s)
    stop = {}
    for pin in lots:
        slide = {k: share[(pin, k)] for k in CRITICAL["slide"] if (pin, k) in share}
        wet = {k: share[(pin, k)] for k in CRITICAL["wet"] if (pin, k) in share}
        why = (["known slide on the property"] if "sea_kslide" in slide else [])
        if slide and max(slide.values()) >= .25 and not why: why.append(f"slope or slide hazard on {round(100 * max(slide.values()))}% of the lot")
        if wet and max(wet.values()) >= .25: why.append(f"wetland or stream corridor on {round(100 * max(wet.values()))}% of the lot")
        if (pin, "fema_flood") in share: why.append("FEMA flood zone")
        if why: stop[pin] = "city and county maps: " + "; ".join(why)
    return stop


# ---------- desk numbers ----------
def comps_table():
    S = pd.read_pickle(os.path.join(T, "sales.pkl"))
    S = S[(S.nb.fillna(0) >= 1) & (S.units.fillna(1) <= 1) & (S.sf.fillna(0) >= 600)].copy(); S["psf"] = S.price / S.sf
    renovated = S[(S.yb < 1990) & ((S.cond >= 4) | (S.yr_reno >= 2005))]       # the after-repair comps, as the target list
    asis = S[S.yb < SCOPE["built_before"]]                                      # what the house sells for as it stands
    return renovated, asis


def near(X, lat, lng, sf, lot, rate, pct):
    """value from up to 8 nearest sales of a similar size (within 1 mi, else 1.5 mi), adjusted for lot size; None under 4 sales"""
    d = np.hypot((X.lng.values - lng) * KX, (X.lat.values - lat) * 69.05)
    size = (X.sf.values >= sf * .65) & (X.sf.values <= sf * 1.35)
    for radius in (1.0, 1.5):
        idx = np.where(size & (d <= radius))[0]
        if len(idx) >= 4: break
    if len(idx) < 4: return None
    c = X.iloc[idx[np.argsort(d[idx])][:8]]
    return float(np.percentile(c.psf, pct)) * sf + (min(lot, 12_000) - float(np.median(c.lot))) * rate * .5


def desk(r, likely, renovated, asis):
    """(grade, why, numbers) for a lot in scope"""
    if not n(r.nb): return None, "vacant lot: the full study grades it (the desk model prices houses)", {}
    ratio = likely / r.av if r.av else SALE_RATIO_DEFAULT
    sf, lot = max(n(r.sf), 400), r.lot; rate = (n(r.av_land) / lot if lot else 0) * ratio
    rehab = max(35_000, sf * REHAB.get(int(n(r.cond, 3)), 65) * (1.1 if n(r.yb, 2000) < 1940 else 1)) + (22_000 if n(r.oil, False) else 0)
    arv = near(renovated, r.lat, r.lng, sf, lot, rate, 40)
    if arv is None: return None, "too few similar sales nearby for a desk value: the full study grades it", {}
    plans = {"R": (arv, rehab)}
    open_ft = max(n(r.gs), n(r.gf), n(r.gr)) if r.pos in ("S", "B", "F") else -1
    if r.pos in ("S", "B", "F") and (r["cov"] if pd.notna(r["cov"]) else 100) <= 35: plans["K"] = (arv + DADU_ADD, rehab + DADU_COST)
    if lot >= 10_000 and open_ft >= 45:
        lot_b = lot - max(5_000, lot - open_ft * math.sqrt(lot) * .9); lot_a = lot - lot_b
        if lot_b >= 5_000 and lot_a >= 5_000:
            arv_a = near(renovated, r.lat, r.lng, sf, lot_a, rate, 40)
            if arv_a: plans["S"] = (arv_a + lot_b * rate * 1.1, rehab + PLAT)
    plan = max(plans, key=lambda p: .7 * plans[p][0] - plans[p][1])
    mao = .7 * plans[plan][0] - plans[plan][1]; best = mao * LIFT[plan]
    sales = near(asis, r.lat, r.lng, sf, lot, rate, 50)
    v = {"assessed": likely} | ({"sales": sales} if sales else {})
    mv = float(np.median(list(v.values())))
    fa, fb = mao / mv, best / mv
    g = "A" if fa >= G["offer_lands"] else "B" if fb >= G["offer_lands"] else "C" if fb >= G["offer_floor"] else "D"
    why = [f"{LABEL[plan]}: cash offer up to {k(mao)} is {int(100 * fa)}% of market value {k(mv)}" + (f"; B or C about {int(100 * fb)}%" if g != "A" else "")]
    if len(v) > 1 and (max(v.values()) - min(v.values())) / mv > G["values_spread_max"]:
        g = "ABCDD"["ABCD".index(g) + 1]; why.append(f"values disagree (assessed {k(likely)}, nearby sales {k(sales)})")
    if pd.notna(r.arm_date) and (pd.Timestamp(today()) - r.arm_date).days < G["recent_sale_years"] * 365.25:
        g = "D"; why.append(f"sold for {k(r.arm_price)} in {r.arm_date:%Y-%m}: a new owner rarely sells")
    return g, "; ".join(why), dict(plan=LABEL[plan], max_offer=round(mao, -3), best_offer=round(best, -3), market_value=round(mv, -3),
                                   sales_value=round(sales, -3) if sales else None)


def grade_list(path, name, zips):
    src = pd.read_csv(path, dtype=str); src["PIN"] = src.PIN.str.strip().str.zfill(10)
    src = src[src.PIN.str.fullmatch(r"\d{10}")].drop_duplicates("PIN")
    if "ZIP" in src:          # the list's own ZIP: lots far outside the parcel data still get the right reason
        away = src[~src.ZIP.fillna("").str[:5].isin(zips)]; src = src[src.ZIP.fillna("").str[:5].isin(zips)]
    else: away = src.iloc[:0]
    cat = src.set_index("PIN").get("Category", pd.Series(dtype=str))
    print(f"{len(src)} lots in {os.path.basename(path)}; loading the Assessor tables", flush=True)
    P = load(list(src.PIN)); renovated, asis = comps_table()
    rows, out = [], [dict(pin=t.PIN, address=n(t.get("Address"), ""), zip=n(t.ZIP, ""), lot_sf=None, scope="not a target ZIP", detail=f"ZIP {t.ZIP}")
                     for _, t in away.iterrows()]
    likely = {pin: round(n(r.av) * ZIP_SALE_RATIO.get(r.zip, SALE_RATIO_DEFAULT), -3) if pd.notna(r.lot) else 0 for pin, r in P.iterrows()}
    rule = {pin: out_of_scope(r, likely[pin], zips) for pin, r in P.iterrows()}
    print(f"checking the critical-area maps for {sum(v is None for v in rule.values()):,} lots", flush=True)
    for pin, why in critical([p for p, v in rule.items() if v is None], P).items(): rule[pin] = ("critical area", why)
    for pin, r in P.iterrows():
        base = dict(pin=pin, address=n(r.addr, ""), zip=n(r.zip, ""), lot_sf=int(r.lot) if pd.notna(r.lot) else None)
        if rule[pin]: out.append(dict(base, scope=rule[pin][0], detail=rule[pin][1])); continue
        g, why, x = desk(r, likely[pin], renovated, asis); house = bool(n(r.nb))
        rows.append(dict(base, desk_grade=g or "", desk_why=why, **{c: x.get(c) for c in ("plan", "max_offer", "best_offer", "market_value", "sales_value")},
                         assessed_value=likely[pin], house_sf=int(n(r.sf)) if house else 0, year_built=int(n(r.yb)) if house else None,
                         condition=COND.get(int(n(r.cond)), "") if house else "", corner=int(n(r.cor)), alley=int(n(r.aly)),
                         house_cover_pct=int(r["cov"]) if pd.notna(r["cov"]) and house else None, bus_ft=int(r.bus) if pd.notna(r.bus) else None,
                         school_ft=int(r.sch) if pd.notna(r.sch) else None,
                         last_market_sale=f"{r.arm_date:%Y-%m}" if pd.notna(r.arm_date) else "", sheet_category=cat.get(pin, "") if len(cat) else "",
                         grade="", grade_by="", grade_why="", stage="", next_step="", assessor=ASSESSOR + pin))
    return pd.DataFrame(rows), pd.DataFrame(out)


# ---------- the full study ----------
def run(mod, pin):
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", PYTHONIOENCODING="utf-8")
    p = subprocess.run([sys.executable, "-m", f"hub.{mod}", pin], cwd=KIT, env=env, capture_output=True, text=True)
    return p.returncode, (p.stderr.strip().splitlines() or [""])[-1]


def study_one(pin):
    """comps, underwriting and the offer menu; a step is skipped when its output is under FRESH_DAYS old and newer than the step before it"""
    before = 0
    for mod, sub in (("comps", "comps"), ("underwrite", "underwrite"), ("structure", "deals")):
        f = os.path.join(HUB, sub, f"{pin}.json"); t = os.path.getmtime(f) if os.path.exists(f) else 0
        if t > before and time.time() - t < FRESH_DAYS * 86400: before = t; continue
        code, err = run(mod, pin)
        if code: return pin, f"{mod}: {err[:120]}"
        before = time.time()
    return pin, ""


def study(pins, source, why):
    from . import pipeline as PL
    from .screen import screen, target_row
    todo = [p for p in pins if not PL.rd("screens", p)]
    if todo:                                   # SOP 1 for each, four at a time (about 30 polite map queries a lot, cached 90 days)
        print(f"screening {len(todo)} lots", flush=True); target_row(todo[0])
        with ThreadPoolExecutor(4) as ex:
            for i, j in enumerate(as_completed([ex.submit(screen, p) for p in todo]), 1):
                try: j.result()
                except Exception as e: print(f"  screen failed: {str(e)[:100]}", flush=True)
                if i % 25 == 0 or i == len(todo): print(f"  screened {i}/{len(todo)}", flush=True)
    notes, done = {}, 0
    with ThreadPoolExecutor(3) as ex:
        for j in as_completed([ex.submit(study_one, p) for p in pins if PL.rd("screens", p)]):
            pin, note = j.result(); notes[pin] = note; done += 1
            if done % 25 == 0 or done == len(pins): print(f"  studied {done}/{len(pins)}", flush=True)
    res = {}
    for pin in pins:
        old = PL.load(pin); r = old or PL.new(pin, source=source, why=why.get(pin, "")); x = PL.refresh(r)
        if old or r.get("grade") in ("A", "B", "C"): PL.save(r)        # a D stays off the board unless it was already on it
        res[pin] = dict(grade=r.get("grade") or "", grade_by=r.get("grade_by") or "", grade_why=r.get("grade_why") or notes.get(pin, ""),
                        stage=r["stage"], next_step=x["next"])
    return res


def summary(name, G_, O_, studied):
    L = [f"# Grades · {name} · {today()}", "", f"{len(G_) + len(O_):,} lots read; {len(O_):,} outside the scope, {len(G_):,} graded.", "",
         "## Outside the scope", "", "| Reason | Lots |", "| --- | --- |"]
    L += [f"| {r} | {c:,} |" for r, c in (O_.scope.value_counts().items() if len(O_) else [])]
    fin = G_.grade.where(G_.grade != "", G_.desk_grade).replace("", "not graded")
    L += ["", "## Grades", "", "| Grade | Lots | of them from the full study |", "| --- | --- | --- |"]
    L += [f"| {g} | {(fin == g).sum():,} | {((fin == g) & (G_.grade != '')).sum():,} |" for g in ("A", "B", "C", "D", "not graded")]
    top = G_[G_.grade.isin(["A", "B"]) | ((G_.grade == "") & G_.desk_grade.isin(["A"]))].head(40)
    if len(top):
        L += ["", "## Best lots", "", "| Lot | ZIP | Grade | Why | Next step |", "| --- | --- | --- | --- | --- |"]
        L += [f"| [{t.address or t.pin}]({t.assessor}) | {t.zip} | {t.grade or t.desk_grade + ' (desk)'} | {t.grade_why or t.desk_why} | {t.next_step} |" for t in top.itertuples()]
    L += ["", f"Full study run for {studied:,} lots; the A, B and C lots are on the deal board." if studied else "No full study run yet: add --study 0.80.", "",
          "Desk grades use Assessor data and nearby sales only; the full study adds the city's maps, the comps grid, underwriting and the offer menu."]
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("csv"); ap.add_argument("--name"); ap.add_argument("--study", type=float, help="study lots whose offer B or C reaches this share of market value, e.g. 0.80")
    ap.add_argument("--zips", help="comma-separated ZIPs (default: config TARGET_ZIPS)")
    a = ap.parse_args()
    name = a.name or os.path.splitext(os.path.basename(a.csv))[0]
    G_, O_ = grade_list(a.csv, name, a.zips.split(",") if a.zips else list(TARGET_ZIPS))
    order = {"A": 0, "B": 1, "C": 2, "": 3, "D": 4}
    fit = pd.to_numeric(G_.best_offer, errors="coerce").fillna(0) / pd.to_numeric(G_.market_value, errors="coerce").fillna(1)
    G_ = G_.assign(o=G_.desk_grade.map(order), m=-fit).sort_values(["o", "m"]).drop(columns=["o", "m"])
    print("desk grades:", G_.desk_grade.replace("", "vacant / thin").value_counts().to_dict(), "| out of scope:", len(O_), flush=True)
    pins = []
    if a.study:
        fit = pd.to_numeric(G_.best_offer, errors="coerce") / pd.to_numeric(G_.market_value, errors="coerce")
        pins = list(G_[(fit >= a.study) | (G_.desk_grade == "")].pin)     # plus the vacant and thin-comps lots the desk could not grade
        print(f"full study for {len(pins)} lots", flush=True)
        res = study(pins, f"{name} {today()}", dict(zip(G_.pin, G_.desk_why)))
        for c in ("grade", "grade_by", "grade_why", "stage", "next_step"): G_[c] = G_.pin.map(lambda p: res.get(p, {}).get(c, ""))
        rank = {"A": 0, "B": 1, "C": 2, "D": 4}
        G_ = G_.assign(o=G_.grade.where(G_.grade != "", G_.desk_grade).map(rank).fillna(3)).sort_values("o", kind="stable").drop(columns="o")
    os.makedirs(OUT, exist_ok=True)
    G_.to_csv(os.path.join(OUT, f"{name}.csv"), index=False); O_.to_csv(os.path.join(OUT, f"{name}_out_of_scope.csv"), index=False)
    open(os.path.join(OUT, f"{name}.md"), "w", encoding="utf-8").write(summary(name, G_, O_, len(pins)))
    print(summary(name, G_, O_, len(pins)))
