"""SOP 2 comps: sales, rent and land comps for one lot, each a grid with adjustments and a low / base / high value.

  python -m hub.comps 2826049121                                  (every product)
  python -m hub.comps 2826049121 --product townhome --sf 1500 --beds 3 --baths 2.5
Reads data/hub/sales.pkl (python -m hub.sales_build) and the Zillow pulls saved in data/hub/zillow/<pin>_listings.json,
<pin>_rentals.json and <pin>_subject.json (SOP 2 step 3: pulled through the Zillow connector for each study).
Writes data/hub/comps/<pin>.json and <pin>.md.

Adjustments come from the market, not from rules of thumb: a regression of log price on size, lot, age, condition,
grade, beds, baths, garage, view, traffic noise and sale month, fitted on the same product within 3 miles over
24 months. Each comp is moved to the subject by those rates, line by line.
"""
import argparse, json, math, os, re
import numpy as np
import pandas as pd

from .config import DATA, HUB, HUD_SAFMR, HUD_SAFMR_SOURCE
from .gis import parcel
from .rules import zone_rules

TODAY = pd.Timestamp("today").normalize()
KC = "https://blue.kingcounty.com/Assessor/eRealProperty/Dashboard.aspx?ParcelNbr="
ZPID = "https://www.zillow.com/homedetails/{}_zpid/"

PRODUCTS = {
    "asis": dict(label="House as-is", kinds=("house",), when="old"),
    "renovated": dict(label="House renovated", kinds=("house",), when="renovated"),
    "new_house": dict(label="New house", kinds=("house",), when="new", sf=2200, beds=4, baths=3, lot=5000),
    "townhome": dict(label="New townhome", kinds=("townhome",), when="new", sf=1500, beds=3, baths=2.5, lot=1200, no_lot=True),
    "cottage": dict(label="Backyard cottage (small new home)", kinds=("house", "townhome"), when="new", sf=900, beds=2, baths=1.5, lot=1000, max_sf=1200, no_lot=True),
    "land": dict(label="Land", kinds=("teardown", "vacant")),
}
# regression terms, the sign each must have (0 = either), and the grid column it reports under
TERMS = [("ln_sf", 1, "size"), ("ln_lot", 1, "lot"), ("eff_age", -1, "age/cond"), ("cond", 1, "age/cond"), ("grade", 1, "age/cond"),
         ("beds", 1, "beds/baths"), ("baths", 1, "beds/baths"), ("garage", 1, "parking"), ("view", 1, "location"), ("noise", -1, "location"),
         ("months", 0, "time")]
COLS = ["size", "lot", "age/cond", "beds/baths", "parking", "location", "time"]
NAMES = {"ln_sf": "size (per 1% more sf)", "ln_lot": "lot (per 1% more sf)", "eff_age": "age (per year since built or renovated)", "cond": "condition (per step)",
         "grade": "build grade (per step)", "beds": "bedroom", "baths": "bath", "garage": "garage", "view": "view", "noise": "traffic noise",
         "months": "market change per month"}
# SOP: 1 mi / 12-18 months / size within 25%; widen to 1.5 mi, then 24 months; past that the card says how far it went
STEPS = [(1.0, 18, .25), (1.5, 18, .25), (1.5, 24, .25), (2.0, 24, .25), (2.0, 36, .25), (2.0, 36, .40), (3.0, 36, .40)]


# ---------- data ----------
def load_sales(lat, lng):
    S = pd.read_pickle(os.path.join(HUB, "sales.pkl"))
    S["mi"] = np.hypot((S.lng - lng) * 69.17 * math.cos(math.radians(lat)), (S.lat - lat) * 69.05)
    S = S[S.mi <= 5].copy()
    S["sy"] = S.date.dt.year
    S["eff_age"] = (S.sy - np.where(S.yr_reno > 0, np.maximum(S.yb, S.yr_reno), S.yb)).clip(lower=0)
    S["months"] = (TODAY - S.date).dt.days / 30.44
    S["ln_sf"] = np.log(S.sf.clip(lower=200)); S["ln_lot"] = np.log(S.lot.clip(lower=500))
    for c in ("garage", "view", "noise"): S[c] = S[c].fillna(False).astype(float)
    S["area"] = S.area.astype(str)
    return S


def subject_facts(pin):
    fx = {}
    try:
        P = pd.read_pickle(os.path.join(DATA, "kc", "target", "parcels.pkl"))
        if pin in P.index:
            r = P.loc[pin]; n = lambda v: 0 if pd.isna(v) else v
            fx = dict(sf=n(r.sf), lot=n(r.lot), beds=n(r.beds), baths=n(r.baths), yb=n(r.yb), yr_reno=n(r.yr_reno), cond=n(r.cond) or 3,
                      grade=n(r.grade) or 7, garage=float(n(r.gar) > 0), view=0.0, noise=float(bool(n(r.noise))), zone=r.zone)
        del P
    except FileNotFoundError:
        pass
    path = os.path.join(HUB, "areas.pkl")
    if os.path.exists(path):
        A = pd.read_pickle(path); fx["area"] = str(A.get(pin, "")); del A
    return fx


def local_spec(S, product, sf):
    """grade, beds, baths and garage of new homes of this size sold nearby: a planned home is valued at the local standard"""
    X = pool(S, product)
    for mi, span in ((2, .25), (3, .40), (5, .60)):
        L = X[(X.mi <= mi) & (X.months <= 36) & ((X.sf / sf - 1).abs() <= span)]
        if len(L) >= 5: break
    if L.empty: return {}
    return dict(grade=int(L.grade.median()), beds=int(round(L.beds.median())), baths=round(L.baths.median() * 4) / 4, garage=float(L.garage.mean() >= .5))


def subject_for(product, fx, args, local=None):
    """the house being valued: the lot's own house (as-is), that house renovated, or a planned new home built to the local standard"""
    p = PRODUCTS[product]; yr = TODAY.year
    if product == "asis": s = dict(fx)
    elif product == "renovated": s = dict(fx, yr_reno=yr, cond=max(4, fx.get("cond", 3)))
    else: s = dict(dict(sf=p.get("sf"), lot=p.get("lot", fx.get("lot")), beds=p.get("beds"), baths=p.get("baths"), yb=yr, yr_reno=0, cond=3,
                        grade=fx.get("grade", 7), garage=0.0, view=fx.get("view", 0.0), noise=fx.get("noise", 0.0), area=fx.get("area", "")), **(local or {}))
    for k in ("sf", "beds", "baths", "lot"):
        if getattr(args, k, None): s[k] = getattr(args, k)
    s["eff_age"] = max(0, yr - (max(s["yb"], s["yr_reno"]) if s.get("yr_reno") else s["yb"]))
    s["ln_sf"] = math.log(max(s["sf"], 200)); s["ln_lot"] = math.log(max(s.get("lot") or 500, 500)); s["months"] = 0.0
    return s


def pool(S, product):
    """sales of the same product (any size, any distance within 5 mi)"""
    p = PRODUCTS[product]
    X = S[S.kind.isin(p["kinds"]) & ~S.changed & (S.price >= 150_000)]
    if p.get("when") is None: return X
    X = X[(X.nb.fillna(1) <= 1) & (X.sf > 0)]
    new = X.yb >= X.sy - 1
    if p["when"] == "new": X = X[new]
    elif p["when"] == "old": X = X[~new]
    elif p["when"] == "renovated": X = X[~new & ((X.yr_reno >= X.sy - 15) | (X.cond >= 4) | (X.yb >= 2000))]
    if p.get("max_sf"): X = X[X.sf <= p["max_sf"] * 1.1]
    return X


# ---------- market-extracted adjustment rates ----------
def fit_rates(X, product, area_fx):
    """log-price regression on the product within 3 mi / 24 months; terms with the wrong sign are dropped"""
    D = X[(X.mi <= 3) & (X.months <= 24)]
    if len(D) < 60: D = X[X.months <= 24]
    lo, hi = D.price.quantile([.01, .99]); D = D[(D.price >= lo) & (D.price <= hi)]
    terms = [t for t in TERMS if not (t[0] == "ln_lot" and PRODUCTS[product].get("no_lot"))]
    terms = [t for t in terms if D[t[0]].std() > 1e-6]
    y = np.log(D.price.values) - D.area.map(area_fx).fillna(0).values   # location is priced once, from all houses (area_effects)
    b, terms, r2 = regress(D, y, terms)
    return dict(n=len(D), r2=r2, rates={t[0]: float(b[i]) for i, t in enumerate(terms)},
                dropped=[t[0] for t in TERMS if t[0] not in {x[0] for x in terms} and t[0] in D.columns])


def regress(D, y, terms):
    for _ in range(len(terms)):
        A = np.column_stack([D[t[0]].values for t in terms] + [np.ones(len(D))])
        b, *_ = np.linalg.lstsq(A, y, rcond=None)
        bad = [i for i, t in enumerate(terms) if t[1] and np.sign(b[i]) != t[1]]
        if not bad: break
        terms = terms[:bad[0]] + terms[bad[0] + 1:]
    resid = y - A @ b
    return b, terms, round(float(1 - resid.var() / y.var()), 2)


def area_effects(S):
    """price level of each Assessor neighborhood (area-subarea), from every house sale within 3 miles over 24 months,
    holding size, lot, age, condition, grade, rooms, garage, view and noise equal. Returned as log differences from the busiest one."""
    D = S[(S.kind == "house") & ~S.changed & (S.nb.fillna(1) <= 1) & (S.sf > 0) & (S.mi <= 3) & (S.months <= 24) & (S.price >= 150_000)]
    lo, hi = D.price.quantile([.01, .99]); D = D[(D.price >= lo) & (D.price <= hi)]
    counts = D.area.value_counts(); areas = list(counts[counts >= 8].index)
    D = D[D.area.isin(areas)]
    D = D.assign(**{"area:" + a: (D.area == a).astype(float) for a in areas[1:]})
    terms = [t for t in TERMS if D[t[0]].std() > 1e-6] + [("area:" + a, 0, "location") for a in areas[1:]]
    b, terms, r2 = regress(D, np.log(D.price.values), terms)
    fx = {areas[0]: 0.0}; fx.update({t[0][5:]: float(b[i]) for i, t in enumerate(terms) if t[0].startswith("area:")})
    return dict(fx=fx, base=areas[0], n=len(D), r2=r2)


def adjust(c, s, rates, area_fx):
    lines = {k: 0.0 for k in COLS}
    for name, _, col in TERMS:
        if name in rates: lines[col] += c.price * rates[name] * (s[name] - c[name])
    if s.get("area") in area_fx and c.area in area_fx: lines["location"] += c.price * (area_fx[s["area"]] - area_fx[c.area])
    return lines


# ---------- one product ----------
def sales_grid(S, product, s, pin, loc):
    X = pool(S, product)
    X = X[X.pin != pin]
    if len(X) < 8: return dict(product=product, label=PRODUCTS[product]["label"], error="too few sales of this product within 5 miles")
    rates = fit_rates(X, product, loc["fx"])
    for mi, mo, span in STEPS:
        C = X[(X.mi <= mi) & (X.months <= mo) & ((X.sf / s["sf"] - 1).abs() <= span)]
        if len(C) >= 4: break
    note = "" if (mi, mo, span) == STEPS[0] else (f"Fewer than 4 sales within 1 mile, 18 months and 25% of the size; widened to {mi:g} miles, {mo} months"
                                                  + (f" and {round(100 * span)}% of the size" if span > .25 else ""))
    if len(C) < 4: note += f"; only {len(C)} found"
    C = C.assign(score=C.mi + 2 * (np.log(C.sf / s["sf"])).abs() + C.months / 18).sort_values("score").head(8)
    rows = []
    for _, c in C.iterrows():
        lines = adjust(c, s, rates["rates"], loc["fx"]); net = sum(lines.values()); gross = sum(abs(v) for v in lines.values())
        rows.append(dict(pin=c.pin, addr=c.addr, link=KC + c.pin, lat=round(c.lat, 6), lng=round(c.lng, 6), date=c.date.strftime("%Y-%m"), price=int(c.price), mi=round(c.mi, 2), sf=int(c.sf),
                         lot=int(c.lot or 0), yb=int(c.yb), reno=int(c.yr_reno or 0), cond=int(c.cond), grade=int(c.grade), beds=int(c.beds), baths=float(c.baths), area=c.area,
                         adj={k: round(v, -2) for k, v in lines.items()}, adjusted=round(c.price + net, -3), gross_pct=round(100 * gross / c.price)))
    vals = np.array([r["adjusted"] for r in rows]); med = float(np.median(vals))
    for r in rows:
        r["flags"] = ([f"{round(100 * (r['adjusted'] / med - 1)):+d}% from median"] if abs(r["adjusted"] / med - 1) > .20 else []) + \
                     ([f"gross adjustment {r['gross_pct']}%"] if r["gross_pct"] > 25 else [])
    clean = [r["adjusted"] for r in rows if not r["flags"]]
    thin = len(rows) < 4 or len(clean) < 3
    keep = list(vals) if len(clean) < 3 else clean
    if len(clean) < 3: note += ("; " if note else "") + f"only {len(clean)} of {len(rows)} comps needed small adjustments, so the range uses all of them: treat it as thin"
    low, base, high = (round(float(np.percentile(keep, q)), -3) for q in (25, 50, 75))
    return dict(product=product, label=PRODUCTS[product]["label"], subject={k: s.get(k) for k in ("sf", "lot", "beds", "baths", "yb", "yr_reno", "cond", "grade", "area")},
                low=low, base=base, high=high, per_sf=round(base / s["sf"]), comps=rows, n=len(rows), note=note, thin=thin,
                rates=dict(n=rates["n"], r2=rates["r2"], dropped=rates["dropped"],
                           pct={k: round(100 * v, 2) for k, v in rates["rates"].items()}))


def land_grid(S, fx, pin, city, zone, lot):
    fam = (re.match(r"[A-Z]+", (zone or "").upper()) or [""])[0]
    X = S[S.kind.isin(("teardown", "vacant")) & (S.pin != pin) & (S.lot >= 2000) & (S.price >= 100_000)]
    X = X[X.zone.fillna("").str.upper().str.match(fam)] if fam else X
    for mi, mo in [(1.0, 18), (1.5, 24), (2.0, 36), (3.0, 36)]:
        C = X[(X.mi <= mi) & (X.months <= mo) & (X.lot / lot).between(.5, 2)]
        if len(C) >= 4: break
    note = "" if (mi, mo) == (1.0, 18) else f"Land sales are sparse; widened to {mi:g} miles and {mo} months"
    C = C.assign(score=C.mi + C.months / 18).sort_values("score").head(10)
    homes = lambda z, l: (lambda h: h if isinstance(h, int) else 4)(zone_rules(city, z, l)["homes"])
    rows = [dict(pin=c.pin, addr=c.addr, link=KC + c.pin, lat=round(c.lat, 6), lng=round(c.lng, 6), date=c.date.strftime("%Y-%m"), price=int(c.price), mi=round(c.mi, 2), zone=c.zone, lot=int(c.lot),
                 kind=c.kind, per_sf=round(c.price / c.lot), homes=homes(c.zone, c.lot), per_home=round(c.price / homes(c.zone, c.lot), -3)) for _, c in C.iterrows()]
    if not rows: return dict(product="land", label="Land", error=f"no {fam} land or teardown sales within 3 miles")
    psf = [r["per_sf"] for r in rows]; ph = [r["per_home"] for r in rows]
    h_subj = homes(zone, lot)
    before = sum(r["date"] < "2026-01" for r in rows)
    caution = []
    if city == "Seattle" and before: caution.append(f"{before} of these {len(rows)} sales closed before Seattle's 2026 NR rules took effect, when a lot allowed fewer homes")
    if lot > max(r["lot"] for r in rows): caution.append("the subject is larger than every land comp, and large lots usually sell for less per square foot: lean to the per-home figure or the low end")
    return dict(product="land", label="Land", subject=dict(lot=lot, zone=zone, homes=h_subj), comps=rows, n=len(rows), note=note,
                low=round(np.percentile(psf, 25) * lot, -3), base=round(np.median(psf) * lot, -3), high=round(np.percentile(psf, 75) * lot, -3),
                per_sf=round(float(np.median(psf))), per_home=round(float(np.median(ph)), -3), by_home=round(float(np.median(ph)) * h_subj, -3),
                caution=("; ".join(caution)[:1].upper() + "; ".join(caution)[1:]) if caution else "")


# ---------- live market (Zillow pulls) ----------
def zillow(pin, kind):
    path = os.path.join(HUB, "zillow", f"{pin}_{kind}.json")
    if not os.path.exists(path): return None
    d = json.load(open(path, encoding="utf-8"))
    if "cols" in d: d["rows"] = [dict(zip(d["cols"], r)) for r in d["rows"]]
    return d


def market_value(pin):
    """what the owner could sell for today: the median of the screen's estimate (assessed value x ZIP sale ratio), the comps' as-is value and
    the Zestimate, whichever exist. No one source is trusted alone: the assessor lags and misses condition, the as-is grid misses slope and
    traffic, the Zestimate misses what the land allows. A vacant lot has no as-is grid, so its comps value is the land comps'."""
    def load(sub, sfx=""):
        f = os.path.join(HUB, sub, f"{pin}{sfx}.json")
        return json.load(open(f, encoding="utf-8")) if os.path.exists(f) else {}
    sc, cp, z = load("screens"), load("comps"), load("zillow", "_subject")
    grid = {g["product"]: g for g in cp.get("products", []) if g.get("base")}
    asis = grid.get("asis") or ({} if (sc.get("facts") or {}).get("house_sf") else grid.get("land", {}))
    v = {k: x for k, x in (("screen", (sc.get("quick") or {}).get("likely_price")), ("comps", asis.get("base")), ("Zillow", z.get("zestimate"))) if x}
    return (round(float(np.median(list(v.values()))), -3) if v else None), v


def norm_addr(a):
    a = re.sub(r"\b(UNIT|APT|SUITE|HOUSE)\b|#", " ", str(a).upper())
    return " ".join(a.replace(".", "").split()[:4])


def listings_for(pin, product, s, ages):
    d = zillow(pin, "listings")
    if not d: return None
    want_new = PRODUCTS[product].get("when") == "new"
    out = []
    for r in d["rows"]:
        if not r.get("sf") or not r.get("price"): continue
        attached = r["type"] == "townhome" or (r.get("lot_sf") or 99999) < 3000
        if product == "townhome" and not attached: continue
        if product == "new_house" and r["type"] == "townhome": continue
        if product in ("asis", "renovated") and attached: continue
        yb = ages.get(norm_addr(r["addr"]))
        if want_new and yb is not None and yb < TODAY.year - 2: continue
        if not want_new and yb is not None and yb >= TODAY.year - 2: continue
        if abs(r["sf"] / s["sf"] - 1) > (.30 if product == "cottage" else .25): continue
        out.append(dict(r, yb=yb, per_sf=round(r["price"] / r["sf"]), link=ZPID.format(r["zpid"])))
    if not out: return dict(n=0, pulled=d["pulled"])
    psf = [r["per_sf"] for r in out]
    return dict(n=len(out), pulled=d["pulled"], median_ask_sf=round(float(np.median(psf))), ceiling=round(float(np.median(psf)) * s["sf"], -3),
                low_ask=min(r["price"] for r in out), high_ask=max(r["price"] for r in out), rows=sorted(out, key=lambda r: r["per_sf"]), source=d["source"])


def rents_for(pin, product, s, zip_):
    d = zillow(pin, "rentals"); subj = zillow(pin, "subject") or {}
    out = dict(hud=None, zestimate=subj.get("rent_zestimate") if product in ("asis", "renovated") else None)
    beds = int(round(s["beds"]))
    if zip_ in HUD_SAFMR: out["hud"] = HUD_SAFMR[zip_].get(min(beds, 4)); out["hud_source"] = HUD_SAFMR_SOURCE.replace("<zip>", zip_)
    if not d: return out
    types = {"townhome": ("townhome",), "cottage": ("townhome", "singleFamily")}.get(product, ("singleFamily",))
    for bed_span, sf_span in ((0, .30), (1, .35), (1, .50)):
        R = [r for r in d["rows"] if r["type"] in types and r.get("beds") is not None and abs(r["beds"] - beds) <= bed_span
             and r.get("sf") and abs(r["sf"] / s["sf"] - 1) <= sf_span]
        if len(R) >= 3: break
    if R:
        v = [r["rent"] for r in R]
        out.update(n=len(R), low=round(float(np.percentile(v, 25)), -1), base=round(float(np.median(v)), -1), high=round(float(np.percentile(v, 75)), -1),
                   rows=sorted(R, key=lambda r: r["rent"]), pulled=d["pulled"])
    return out


# ---------- run ----------
def comps(pin, products=None, args=None, save=True):
    p = parcel(pin); lat = sum(q[1] for q in p["ring"]) / len(p["ring"]); lng = sum(q[0] for q in p["ring"]) / len(p["ring"])
    S = load_sales(lat, lng); fx = subject_facts(pin)
    screen_path = os.path.join(HUB, "screens", f"{pin}.json")
    zone = json.load(open(screen_path))["zone"] if os.path.exists(screen_path) else fx.get("zone")
    try:
        P = pd.read_pickle(os.path.join(DATA, "kc", "target", "parcels.pkl"))[["addr", "yb"]]
        ages = {norm_addr(a): int(y) for a, y in zip(P.addr, P.yb) if not pd.isna(y) and y > 0}
    except FileNotFoundError:
        ages = {}
    args = args or argparse.Namespace()
    loc = area_effects(S)
    out = dict(pin=pin, address=p["addr"], city=p["city"], zip=p["zip"], lat=round(lat, 6), lng=round(lng, 6), zone=zone, as_of=TODAY.strftime("%Y-%m-%d"),
               sales_through=S.date.max().strftime("%Y-%m-%d"), area=fx.get("area"),
               location=dict(base=loc["base"], n=loc["n"], r2=loc["r2"], pct={a: round(100 * v, 1) for a, v in loc["fx"].items()}), products=[])
    for prod in products or list(PRODUCTS):
        if prod == "land":
            g = land_grid(S, fx, pin, p["city"], zone, getattr(args, "lot", None) or fx.get("lot"))
        else:
            if prod in ("asis", "renovated") and not fx.get("sf"): continue
            local = local_spec(S, prod, getattr(args, "sf", None) or PRODUCTS[prod]["sf"]) if PRODUCTS[prod]["when"] == "new" else None
            s = subject_for(prod, fx, args, local)
            g = sales_grid(S, prod, s, pin, loc)
            if "error" not in g:
                g["listings"] = listings_for(pin, prod, s, ages)
                g["rents"] = rents_for(pin, prod, s, p["zip"])
        out["products"].append(g)
    if save:
        d = os.path.join(HUB, "comps"); os.makedirs(d, exist_ok=True)
        json.dump(out, open(os.path.join(d, f"{pin}.json"), "w"), indent=1, default=str)
        open(os.path.join(d, f"{pin}.md"), "w", encoding="utf-8").write(markdown(out))
    return out


def markdown(o):
    m = lambda v: f"${v:,.0f}" if isinstance(v, (int, float)) and v else "n/a"
    k = lambda v: (f"{'+' if v > 0 else '-'}{abs(v) / 1000:.0f}k" if abs(v) >= 500 else "0")
    L = [f"# Comps · {o['address']}, {o['city']} {o['zip']}", "",
         f"PIN {o['pin']} · zone {o['zone']} · valued {o['as_of']} · King County sales recorded through {o['sales_through']}", "",
         f"Location is priced by Assessor neighborhood, from {o['location']['n']:,} house sales within 3 miles (fit R² {o['location']['r2']}): "
         f"the subject's neighborhood {o['area']} sells "
         + (f"{o['location']['pct'][o['area']]:+.0f}% against {o['location']['base']}, the busiest one nearby; " if o['area'] in o['location']['pct'] else "at an unmeasured level; ")
         + "each comp in another neighborhood is moved by the difference.", "",
         "| Product | Low | Base | High | Base $/sf | Comps |", "| --- | --- | --- | --- | --- | --- |"]
    for g in o["products"]:
        if "error" in g: L.append(f"| {g['label']} | | | | | {g['error']} |"); continue
        L.append(f"| {g['label']} | {m(g['low'])} | **{m(g['base'])}** | {m(g['high'])} | {m(g['per_sf'])} | {g['n']}{' (thin)' if g.get('thin') else ''} |")
    for g in o["products"]:
        if "error" in g: continue
        L += ["", f"## {g['label']}", ""]
        if g["product"] == "land":
            sj = g["subject"]
            L += [f"Subject: {sj['lot']:,} sf, zone {sj['zone']}, {sj['homes']} homes by right.", "",
                  f"Value {m(g['low'])} to {m(g['high'])}, base **{m(g['base'])}** at {m(g['per_sf'])}/sf of land; "
                  f"by the home: {m(g['per_home'])} per buildable home × {sj['homes']} = {m(g['by_home'])}.", ""]
            if g["note"]: L += [f"_{g['note']}._", ""]
            L += [f"_{g['caution']}._", "", "| Sale | Date | Price | Miles | Zone | Lot sf | $/sf land | Homes allowed | $/home |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
            L += [f"| [{r['addr']}]({r['link']}) ({r['kind']}) | {r['date']} | {m(r['price'])} | {r['mi']} | {r['zone']} | {r['lot']:,} | {m(r['per_sf'])} | {r['homes']} | {m(r['per_home'])} |" for r in g["comps"]]
            continue
        sj = g["subject"]
        L += [f"Subject: {sj['sf']:,.0f} sf, {sj['beds']:.0f} bd / {sj['baths']:g} ba, lot {sj['lot']:,.0f} sf, built {sj['yb']:.0f}"
              + (f", renovated {sj['yr_reno']:.0f}" if sj.get("yr_reno") else "") + f", condition {sj['cond']:.0f}, grade {sj['grade']:.0f}.", "",
              f"Value {m(g['low'])} to {m(g['high'])}, base **{m(g['base'])}** ({m(g['per_sf'])}/sf). Base is the median adjusted sale; low and high are the 25th and 75th percentiles of " + ("all comps" if g.get("thin") else "the comps without flags") + ".", ""]
        if g["note"]: L += [f"_{g['note']}._", ""]
        head = ["Sale", "Date", "Price", "Mi", "Sf", "Lot", "Built / reno", "Cond", "Bd/Ba"] + [c.title() for c in COLS] + ["Adjusted", "Flags"]
        L += ["| " + " | ".join(head) + " |", "| --- " * len(head) + "|"]
        for r in g["comps"]:
            L.append(f"| [{r['addr']}]({r['link']}) | {r['date']} | {m(r['price'])} | {r['mi']} | {r['sf']:,} | {r['lot']:,} | {r['yb']}{' / ' + str(r['reno']) if r['reno'] else ''} | "
                     f"{r['cond']} | {r['beds']}/{r['baths']:g} | " + " | ".join(k(r["adj"][c]) for c in COLS) + f" | **{m(r['adjusted'])}** | {'; '.join(r['flags'])} |")
        rt = g["rates"]
        named = [f"{NAMES[n]} {v / 100 if n in ('ln_sf', 'ln_lot') else -v if n == 'months' else v:+.2f}%" for n, v in rt["pct"].items() if n in NAMES]
        L += ["", f"Adjustment rates from {rt['n']} sales of this product within 3 miles over 24 months (fit R² {rt['r2']}): " + ", ".join(named) + "."
              + (f" Not used (wrong sign or no variation): {', '.join(NAMES[d].split(' (')[0] for d in rt['dropped'])}." if rt["dropped"] else "")]
        li = g.get("listings")
        if li and li.get("n"):
            L += ["", f"Live market (Zillow, {li['pulled']}): {li['n']} comparable listings asking {m(li['low_ask'])} to {m(li['high_ask'])}, median {m(li['median_ask_sf'])}/sf; "
                  f"at the subject's size that is a ceiling of about {m(li['ceiling'])}."
                  + (" Base is above what comparable listings ask: the market may be softening or the listings may be lesser homes; check them, and lean to the low end until they sell." if g["base"] > li["ceiling"] else ""),
                  "", "Listings: " + "; ".join(f"[{r['addr']}]({r['link']}) {m(r['price'])} ({r['sf']:,} sf{', built ' + str(r['yb']) if r.get('yb') else ''})" for r in li["rows"][:8])]
        elif li is not None:
            L += ["", f"Live market (Zillow, {li['pulled']}): no comparable listings within 1 mile."]
        rn = g.get("rents") or {}
        if rn.get("n") or rn.get("zestimate") or rn.get("hud"):
            parts = []
            if rn.get("n"): parts.append(f"{rn['n']} rental listings {m(rn['low'])} to {m(rn['high'])}, base **{m(rn['base'])}**/mo")
            if rn.get("zestimate"): parts.append(f"Zillow Rent Zestimate {m(rn['zestimate'])}/mo")
            if rn.get("hud"): parts.append(f"HUD fair-market floor {m(rn['hud'])}/mo")
            L += ["", "Rent: " + "; ".join(parts) + "."]
            if rn.get("rows"): L += ["", "Rentals: " + "; ".join(f"[{r['addr']}]({r['url']}) {m(r['rent'])} ({r['beds']} bd, {r['sf']:,} sf)" for r in rn["rows"][:6])]
    L += ["", "Sources: King County Assessor sales and building records (arm's-length sales only: one parcel, warranty deed, no related-party, bank, auction or other non-market warning); "
          "Zillow connector for listings and rents; HUD Small Area FMR. Buyer and seller names are not read."]
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pin"); ap.add_argument("--product", choices=list(PRODUCTS))
    ap.add_argument("--sf", type=float); ap.add_argument("--beds", type=float); ap.add_argument("--baths", type=float); ap.add_argument("--lot", type=float)
    a = ap.parse_args()
    o = comps(a.pin, [a.product] if a.product else None, a)
    print(markdown(o))
