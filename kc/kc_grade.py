"""Grade King County projects and firms the same way as Shoreline (config.yaml scoring_weights):
completed_projects 30, low_resubmittals 25, speed_to_issue 15, inspection_pass 15, recency 10, license_good_standing 5.
A metric a jurisdiction does not publish (review cycles, application dates, inspections) is left out and its weight is
spread over the metrics that exist, so firms are graded on what can be verified. Firms with < 2 projects are unscored.
Letter grades: A >= 85, B >= 70, C >= 55, D >= 40, F < 40.
Inputs: data/kc/kc_newbuild.csv, city_projects_*.csv, city_trades_*.csv, kc_li_match.csv, Shoreline data/*.csv, kc_geo.json
Outputs: data/kc/kc_projects.csv, kc_firms_graded.csv, King_County_Trade_Intel_2017-2026.xlsx (rewritten).
Run with cwd = kit dir."""
import json, re
import numpy as np, pandas as pd, yaml

K = "data/kc/"
TODAY = pd.Timestamp("2026-10-16")
W = yaml.safe_load(open("config.yaml"))["scoring_weights"]
exec(open("kc/kc_build.py", encoding="utf-8").read().split("# ---------------- builder scoring")[0])  # nb, cp, ct, builder_key, akey
li = pd.read_csv(K + "kc_li_match.csv", dtype=str).set_index("name")
geo = json.load(open(K + "kc_geo.json"))

# ---------------- projects: one per permit (unit lots of one permit = one project), else per parcel ----------------
# a project = one site (house number + street; unit-lot townhomes "824 A/B/C S Orcas St" share a site), like Shoreline parcels
nb["proj"] = np.where(nb.address.fillna("").str.match(r"^\s*\d+"), nb.site, "pin|" + nb.pin)
CAT = {"Detached house": "NEW SFR", "Townhome / small-lot": "TOWNHOUSE", "Duplex / multi-unit bldg": "SMALL MULTIFAMILY",
       "Multiple homes on parcel": "DADU"}
nb["cat"] = nb["product"].map(CAT)
sold = nb.sale_date.notna()
g = nb.groupby("proj")
pr = g.agg(jurisdiction=("jurisdiction", "first"), address=("address", "first"), pins=("pin", lambda s: list(dict.fromkeys(s))),
           homes=("pin", "count"), units=("units", "sum"), cat=("cat", lambda s: s.mode().iat[0]), zoning=("zoning", "first"),
           yr_built=("yr_built", "max"), sqft=("sqft", "median"), beds=("beds", "median"), permit=("permit", "first"),
           permit_issued=("permit_issued", "min"), permit_value=("permit_value", "sum"), sold=("sale_date", "count"),
           last_sale=("sale_date", "max"), median_price=("sale_price", "median"), median_psf=("sale_psf", "median"),
           builder=("builder", lambda s: s.dropna().mode().iat[0] if s.notna().any() else None),
           desc=("permit_desc", "first")).reset_index()
pr = pr[pr.units <= 9]                       # same "< 10 unit" scope as Shoreline
pr["phase"] = np.select([pr.sold >= pr.homes, pr.sold > 0, pr.yr_built >= 2026], ["Completed & sold", "Selling", "Under construction"], "Completed")
# city detail for Tier A sites
cp["site"] = cp["site"].fillna("")
site_of = nb.drop_duplicates("pin").set_index("pin").site
pr["site"] = pr.pins.map(lambda ps: site_of.get(ps[0]))
cd = cp.groupby("site").agg(applied=("applied", "min"), issued_c=("issued", "min"), finaled=("finaled", "max"),
                            review_cycles=("review_cycles", "max"), contractor=("contractor", lambda s: next((x for x in s if isinstance(x, str) and x), "")),
                            link=("link", "first"))
pr = pr.join(cd, on="site")
pr["speed_to_issue"] = (pr.issued_c - pr.applied).dt.days
tsite = ct.groupby(["site", "trade"]).contractor.first().reset_index()
pr["trades"] = pr.site.map(tsite.groupby("site").apply(lambda d: "; ".join(f"{t}: {c}" for t, c in zip(d.trade, d.contractor))))
# lot + terrain
def lotinfo(ps):
    gs = [geo[p] for p in ps if p in geo]
    if not gs: return pd.Series({"lng": None, "lat": None, "lot_sqft": None, "slope": None, "terrain": None})
    sl = [x.get("slope") for x in gs if x.get("slope") is not None]
    t = max(gs, key=lambda x: x.get("slope") or -1).get("terrain")
    return pd.Series({"lng": np.mean([x["c"][0] for x in gs]), "lat": np.mean([x["c"][1] for x in gs]),
                      "lot_sqft": sum(x["sqft"] for x in gs), "slope": max(sl) if sl else None, "terrain": t})
pr = pd.concat([pr, pr.pins.apply(lotinfo)], axis=1)

# Shoreline: keep its richer eTRAKiT grading (inspections, resubmittals) by merging its metrics in
try:
    sp = pd.read_csv("data/permits.csv", dtype={"parcel": str})
    sp["applied"] = pd.to_datetime(sp.applied, errors="coerce", format="mixed"); sp["issued"] = pd.to_datetime(sp.issued, errors="coerce", format="mixed")
    spp = sp.groupby("parcel").agg(insp=("inspections", "sum"), fail=("insp_fail", "sum"), resub=("resubmittals", "max"),
                                   applied=("applied", "min"), issued=("issued", "min"))
    pin2proj = {p: i for i, ps in pr.pins.items() for p in ps}
    spp["row"] = spp.index.map(pin2proj)
    spp = spp.dropna(subset=["row"]).groupby("row").agg(insp=("insp", "sum"), fail=("fail", "sum"), resub=("resub", "max"),
                                                       applied=("applied", "min"), issued=("issued", "min"))
    pr.loc[spp.index, "insp"] = spp.insp; pr.loc[spp.index, "insp_fail"] = spp.fail
    pr.loc[spp.index, "review_cycles"] = pr.loc[spp.index, "review_cycles"].fillna(spp.resub)
    pr.loc[spp.index, "speed_to_issue"] = pr.loc[spp.index, "speed_to_issue"].fillna((spp.issued - spp.applied).dt.days)
except FileNotFoundError:
    pass

# ---------------- firm grading ----------------
def lic(name):
    r = li.loc[name] if name in li.index else None
    if r is None or isinstance(r, pd.DataFrame): return None
    return r


def pct(s, invert=False):
    r = s.rank(pct=True)
    return 1 - r if invert else r


def grade(df, role):
    f = df.copy()
    parts = {"completed_projects": pct(np.log1p(f.completed)),
             "low_resubmittals": pct(f.review_cycles, invert=True) if f.review_cycles.notna().any() else None,
             "speed_to_issue": pct(f.speed_to_issue, invert=True) if f.speed_to_issue.notna().any() else None,
             "inspection_pass": pct(f.insp_pass) if f.insp_pass.notna().any() else None,
             "recency": pct(-(TODAY - f.last_activity).dt.days),
             "license_good_standing": f.license_ok.astype(float)}
    num = pd.Series(0.0, index=f.index); den = pd.Series(0.0, index=f.index)
    for k, s in parts.items():
        if s is None: continue
        has = s.notna()
        num += np.where(has, W[k] * s.fillna(0), 0); den += np.where(has, W[k], 0)
    f["score"] = (100 * num / den).round(0).where(f.projects >= 2)
    f["metrics_used"] = [", ".join(k.replace("_", " ") for k, s in parts.items() if s is not None and pd.notna(s.loc[i])) for i in f.index]
    f["grade"] = pd.cut(f.score, [-1, 40, 55, 70, 85, 101], labels=["F", "D", "C", "B", "A"], right=False).astype(str).replace("nan", "")
    f["role"] = role
    return f


done = pr.phase.isin(["Completed & sold", "Completed", "Selling"])
bl = pr.dropna(subset=["builder"]).assign(done=done).groupby("builder").agg(
    projects=("proj", "count"), completed=("done", "sum"), homes=("homes", "sum"), units=("units", "sum"),
    jurisdictions=("jurisdiction", lambda s: "; ".join(s.value_counts().index[:3])), review_cycles=("review_cycles", "median"),
    speed_to_issue=("speed_to_issue", "median"), insp=("insp", "sum"), insp_fail=("insp_fail", "sum"),
    last_activity=("last_sale", "max"), median_psf=("median_psf", "median"), median_price=("median_price", "median"))
bl["last_activity"] = bl.last_activity.fillna(pr.groupby("builder").permit_issued.max())
bl["insp_pass"] = (1 - bl.insp_fail / bl.insp).where(bl.insp > 0)
raw = nb.dropna(subset=["builder"]).groupby("builder").builder_seller.agg(lambda s: list(dict.fromkeys(s)))
lic_rows = {b: next((lic(n) for n in raw.get(b, []) + [b] if lic(n) is not None), None) for b in bl.index}
bl["license"] = [r.li_license if r is not None else "" for r in lic_rows.values()]
bl["license_status"] = [r.li_status if r is not None else "no L&I record (developer entity?)" for r in lic_rows.values()]
bl["license_expires"] = [r.li_expires if r is not None else "" for r in lic_rows.values()]
bl["license_ok"] = [(r is not None and str(r.li_status).upper() == "ACTIVE") for r in lic_rows.values()]
bl = grade(bl, "Builder / developer")

ct["issued"] = pd.to_datetime(ct.issued, errors="coerce")
tf = ct.groupby("contractor").agg(projects=("site", "nunique"), trades=("trade", lambda s: "; ".join(s.value_counts().index[:2])),
                                  builders_served=("builder", "nunique"), jurisdictions=("jurisdiction", lambda s: "; ".join(sorted(s.unique()))),
                                  last_activity=("issued", "max"))
tf["completed"] = tf.projects
for c in ("review_cycles", "speed_to_issue", "insp_pass"): tf[c] = np.nan
lr = [lic(n) for n in tf.index]
tf["license"] = [r.li_license if r is not None else "" for r in lr]
tf["license_status"] = [r.li_status if r is not None else "no L&I match" for r in lr]
tf["license_expires"] = [r.li_expires if r is not None else "" for r in lr]
tf["license_ok"] = [(r is not None and str(r.li_status).upper() == "ACTIVE") for r in lr]
tf = grade(tf, "Trade contractor")

firms = pd.concat([bl, tf]).sort_values(["score", "projects"], ascending=False)
firms.index.name = "firm"
firms.drop(columns=["license_ok"]).round(2).to_csv(K + "kc_firms_graded.csv")
gmap = bl.grade.to_dict(); smap = bl.score.to_dict()
pr["builder_grade"] = pr.builder.map(gmap); pr["builder_score"] = pr.builder.map(smap)
pr.drop(columns=["site"]).to_csv(K + "kc_projects.csv", index=False)

with pd.ExcelWriter(K + "King_County_Trade_Intel_2017-2026.xlsx") as xw:
    bl.drop(columns=["license_ok", "role"]).reset_index().round(2).to_excel(xw, sheet_name="Builders graded", index=False)
    tf.drop(columns=["license_ok", "role", "completed", "review_cycles", "speed_to_issue", "insp_pass"]).reset_index().round(2).to_excel(xw, sheet_name="Trades graded", index=False)
    pr.drop(columns=["site", "pins"]).to_excel(xw, sheet_name="Projects", index=False)
    pd.read_csv(K + "kc_coverage.csv").to_excel(xw, sheet_name="Coverage", index=False)
print("projects", len(pr), pr.phase.value_counts().to_dict(), "| with coords", pr.lat.notna().sum())
print("builders graded", bl.score.notna().sum(), bl.grade.value_counts().to_dict(), "| trades graded", tf.score.notna().sum(), tf.grade.value_counts().to_dict())
print(bl.sort_values("score", ascending=False).head(12)[["projects", "homes", "jurisdictions", "review_cycles", "speed_to_issue", "license_status", "score", "grade", "metrics_used"]].to_string())
