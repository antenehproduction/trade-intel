"""Countywide merge + scoring. Inputs: data/kc/kc_newbuild.csv (Assessor, all 40 jurisdictions),
data/kc/city_projects_*.csv + city_trades_*.csv (Seattle, Bellevue), Shoreline eTRAKiT data (data/permits.csv,
data/trade_permits.csv, data/map_projects.json). Outputs in data/kc/:
  kc_builders_scored.csv, kc_trades_scored.csv, kc_coverage.csv, King_County_Trade_Intel_2017-2026.xlsx
Run with cwd = kit dir."""
import json, math, re
import numpy as np, pandas as pd

K = "data/kc/"
TODAY = pd.Timestamp("2026-10-16")
nb = pd.read_csv(K + "kc_newbuild.csv", dtype={"pin": str, "permit": str}, parse_dates=["sale_date", "permit_issued"])

# ---------------- builder name normalization ----------------
ALIAS = [(r"^SSHI\b|D ?R HORTON", "D.R. HORTON (SSHI LLC)"), (r"^KBHPNW\b|\bKB HOME", "KB HOME (KBHPNW LLC)"),
         (r"^TOLL\b", "TOLL BROTHERS"), (r"^LENNAR\b", "LENNAR NORTHWEST"), (r"^CALATLANTIC\b", "CALATLANTIC HOMES (now LENNAR)"),
         (r"^PULTE\b|^CENTEX\b", "PULTE / CENTEX HOMES"), (r"^MAINVUE\b", "MAINVUE HOMES"), (r"^POLYGON\b", "POLYGON HOMES"),
         (r"^RICHMOND AMERICAN\b", "RICHMOND AMERICAN HOMES"), (r"^TRI ?POINTE\b", "TRI POINTE HOMES"), (r"^LGI HOMES\b", "LGI HOMES"),
         (r"^ICHIJO\b", "ICHIJO USA"), (r"^SOUNDBUILT\b", "SOUNDBUILT HOMES"), (r"^HARBOUR HOMES\b", "HARBOUR HOMES"),
         (r"^QUADRANT\b", "QUADRANT HOMES"), (r"^JOHN DAY HOMES\b", "JOHN DAY HOMES")]


def builder_key(n):
    if not isinstance(n, str) or not n: return None
    n = re.sub(r"\s*\+.*$", "", n).strip()
    for pat, name in ALIAS:
        if re.search(pat, n): return name
    n = re.sub(r"\b(LLC|INC|CORP|CORPORATION|CO|LTD|LP|L P)\b", "", n)
    return re.sub(r"\s+", " ", n).strip(" ,&")


nb["builder"] = nb.builder_seller.map(builder_key)


def akey(a):
    """Site key: house number + street, with unit letters and zip removed (Seattle unit lots share one permit)."""
    a = re.sub(r"\s+", " ", str(a or "").upper()).strip()
    a = re.sub(r"\s\d{5}(-\d{4})?$", "", a)
    a = re.sub(r"^(\d+)\s+[A-Z]\s+(?=[NSEW]{0,2}\s*\S)", r"\1 ", a) if re.match(r"^\d+\s+[A-Z]\s+\S", a) else a
    a = re.sub(r"\b(UNIT|APT|#)\s*\S+$", "", a)
    return re.sub(r"\s+", " ", a).strip()


nb["site"] = nb.jurisdiction + "|" + nb.address.map(akey)
site_builder = nb.dropna(subset=["builder"]).groupby("site").builder.agg(lambda s: s.mode().iat[0])
pin_builder = nb.dropna(subset=["builder"]).set_index("pin").builder.to_dict()

# ---------------- city detail: Seattle, Bellevue, Shoreline ----------------
cp = [pd.read_csv(K + f"city_projects_{c}.csv", dtype={"pin": str}) for c in ("seattle", "bellevue")]
cp = pd.concat(cp)
cp["site"] = cp.jurisdiction + "|" + cp.address.map(akey)
cp["builder"] = cp.pin.map(pin_builder).fillna(cp.site.map(site_builder))
ct = pd.concat([pd.read_csv(K + f"city_trades_{c}.csv", dtype={"pin": str}) for c in ("seattle", "bellevue")])
ct["site"] = ct.jurisdiction + "|" + ct.address.map(akey)
ct["builder"] = ct.get("pin", pd.Series(dtype=str)).map(pin_builder).fillna(ct.site.map(site_builder))

# Shoreline (eTRAKiT harvest)
try:
    mp = json.load(open("data/map_projects.json"))
    sp = pd.read_csv("data/permits.csv", dtype={"parcel": str})
    sp = sp[sp.parcel.isin({p["pin"] for p in mp})]
    shore = pd.DataFrame({"jurisdiction": "Shoreline", "permit": sp.permit, "kind": sp.type, "address": sp.address, "pin": sp.parcel,
                          "applied": pd.to_datetime(sp.applied, errors="coerce", format="mixed").dt.strftime("%Y-%m-%d"),
                          "issued": pd.to_datetime(sp.issued, errors="coerce", format="mixed").dt.strftime("%Y-%m-%d"),
                          "finaled": pd.to_datetime(sp.finaled, errors="coerce", format="mixed").dt.strftime("%Y-%m-%d"),
                          "status": sp.status, "contractor": sp.contractor.fillna(""), "review_cycles": sp.resubmittals,
                          "description": sp.description})
    shore["site"] = "Shoreline|" + shore.address.map(akey)
    shore["builder"] = shore.pin.map(pin_builder).fillna(shore.site.map(site_builder))
    cp = pd.concat([cp, shore])
    st = pd.read_csv("data/trade_permits.csv", dtype={"parcel": str})
    st = st[st.parcel.isin({p["pin"] for p in mp})]
    kind = (st.subtype.fillna("") + " " + st.description.fillna("")).str.upper()
    st_trade = np.select([kind.str.contains("FIRE|SPRINK"), kind.str.contains("SEWER|WWU"), kind.str.contains("ELECTR"),
                          kind.str.contains("PLUMB|MECH|GAS|FURNACE|HEAT"), kind.str.contains("RIGHT|ROW")],
                         ["fire_sprinkler", "side_sewer", "electrical", "mechanical_plumbing", "right_of_way"], "other")
    shore_t = pd.DataFrame({"jurisdiction": "Shoreline", "permit": st.permit, "trade": st_trade, "address": st.address, "pin": st.parcel,
                            "issued": pd.to_datetime(st.issued, errors="coerce", format="mixed").dt.strftime("%Y-%m-%d"),
                            "contractor": st.contractor.fillna(""), "description": st.description})
    shore_t["site"] = "Shoreline|" + shore_t.address.map(akey)
    shore_t["builder"] = shore_t.pin.map(pin_builder)
    ct = pd.concat([ct, shore_t])
except FileNotFoundError:
    pass
for c in ("applied", "issued", "finaled"):
    cp[c] = pd.to_datetime(cp[c], errors="coerce")
cp["review_days_calc"] = (cp.issued - cp.applied).dt.days
cp["build_days"] = (cp.finaled - cp.issued).dt.days

# ---------------- builder scoring ----------------
grp_psf = nb.groupby(["jurisdiction", "product"]).sale_psf.median()
nb["psf_index"] = nb.sale_psf / pd.Series(list(zip(nb.jurisdiction, nb["product"]))).map(grp_psf).values
nb["permit_to_sale_days"] = (nb.sale_date - nb.permit_issued).dt.days.where(lambda d: d.between(60, 1500))
b = nb.dropna(subset=["builder"]).groupby("builder").agg(
    homes=("pin", "count"), jurisdictions=("jurisdiction", "nunique"),
    main_markets=("jurisdiction", lambda s: "; ".join(s.value_counts().index[:3])),
    product_mix=("product", lambda s: "; ".join(f"{k} {v}" for k, v in s.value_counts().head(2).items())),
    median_sqft=("sqft", "median"), median_price=("sale_price", "median"), median_psf=("sale_psf", "median"),
    psf_vs_market=("psf_index", "median"), permit_to_sale_days=("permit_to_sale_days", "median"),
    first_sale=("sale_date", "min"), last_sale=("sale_date", "max"),
    homes_last_3y=("sale_date", lambda s: int((s >= TODAY - pd.DateOffset(years=3)).sum())))
cd = cp.dropna(subset=["builder"]).groupby("builder").agg(city_permits=("permit", "nunique"), median_review_days=("review_days_calc", "median"),
                                                          median_review_cycles=("review_cycles", "median"), median_build_days=("build_days", "median"))
b = b.join(cd)
tp = ct.dropna(subset=["builder"])
tp = tp[tp.contractor.fillna("").str.len() > 2]
partners = tp.groupby(["builder", "trade"]).contractor.agg(lambda s: s.value_counts().index[0])
b["trade_partners"] = partners.groupby(level=0).apply(lambda s: "; ".join(f"{t}: {c}" for (_, t), c in s.items()))
q = b[b.homes >= 3].copy()


def pct(s, invert=False):
    r = s.rank(pct=True)
    return (1 - r if invert else r).fillna(.5)


q["score"] = (25 * pct(np.log1p(q.homes)) + 20 * pct(q.homes_last_3y / q.homes) + 20 * pct(q.permit_to_sale_days, invert=True)
              + 20 * pct(q.psf_vs_market) + 15 * pct(q.jurisdictions)).round(0)
b = b.join(q.score).sort_values(["score", "homes"], ascending=False)
b["tier"] = np.select([b.homes >= 100, b.homes >= 20, b.homes >= 3], ["Production (100+)", "Mid-size (20-99)", "Small (3-19)"], "Micro (1-2)")
b.round(2).to_csv(K + "kc_builders_scored.csv")

# ---------------- trade partners ----------------
ct["issued"] = pd.to_datetime(ct.issued, errors="coerce")
ct["contractor"] = ct.contractor.fillna("").str.strip()
ct = ct[(ct.contractor.str.len() > 2) & ~ct.contractor.str.upper().isin(["OWNER", "HOMEOWNER", "OWNER BUILDER", "TBD", "N/A", "NONE", "UNKNOWN"])]
ckey = ct.contractor.str.upper().str.replace(r"[.,]", "", regex=True).str.replace(r"\s+", " ", regex=True)
ct["contractor"] = ckey.map(ct.groupby(ckey).contractor.agg(lambda s: s.value_counts().index[0]))  # one spelling per firm
t = ct.groupby(["trade", "contractor"]).agg(
    new_build_sites=("site", "nunique"), permits=("permit", "nunique"), builders_served=("builder", "nunique"),
    top_builders=("builder", lambda s: "; ".join(s.dropna().value_counts().index[:3])),
    jurisdictions=("jurisdiction", lambda s: "; ".join(sorted(s.unique()))), last_permit=("issued", "max")).reset_index()
t = t.sort_values(["trade", "new_build_sites"], ascending=[True, False])
t.to_csv(K + "kc_trades_scored.csv", index=False)

# ---------------- coverage ----------------
PORTALS = {"Seattle": ("A", "Open data (Socrata) - permits, trades, electrical, review times"),
           "Bellevue": ("A", "Open data (ArcGIS) - permits incl. trade permits; MyBuildingPermit portal"),
           "Shoreline": ("A", "eTRAKiT harvest (inspections, resubmittals, trades)"),
           "Seatac": ("B", "ArcGIS 'Permits' layer, latest 500 records only"),
           "Mercer Island": ("B", "TRAKiT activity layer, recent records only"),
           "Unincorporated King County": ("C", "Accela portal only (no open data)")}
cov = nb.groupby("jurisdiction").agg(new_homes=("pin", "count"), sold=("sale_price", "count"), builder_identified=("builder", "count"),
                                     median_psf=("sale_psf", "median")).reset_index()
cov["tier"] = cov.jurisdiction.map(lambda j: PORTALS.get(j, ("C",))[0])
cov["permit_detail_source"] = cov.jurisdiction.map(lambda j: PORTALS.get(j, ("C", "Assessor permit file only; city portal not yet harvested"))[1])
cov["builder_identified_pct"] = (100 * cov.builder_identified / cov.new_homes).round(0)
cov = cov.sort_values("new_homes", ascending=False)
cov.to_csv(K + "kc_coverage.csv", index=False)

with pd.ExcelWriter(K + "King_County_Trade_Intel_2017-2026.xlsx") as xw:
    b.reset_index().round(2).to_excel(xw, sheet_name="Builders", index=False)
    t.to_excel(xw, sheet_name="Trade partners", index=False)
    cov.to_excel(xw, sheet_name="Coverage", index=False)
    nb.drop(columns=["site", "psf_index"]).to_excel(xw, sheet_name="New homes 2017+", index=False)
print("builders", len(b), "scored", b.score.notna().sum(), "| trade firms", t.contractor.nunique(), "| city permits matched to builder",
      cp.builder.notna().sum(), "/", len(cp), "| trade permits matched", ct.builder.notna().sum(), "/", len(ct))
print(b.head(15)[["homes", "main_markets", "median_psf", "psf_vs_market", "permit_to_sale_days", "homes_last_3y", "score", "tier"]].to_string())
sm = b[(b.tier == "Small (3-19)")].head(10)
print(sm[["homes", "main_markets", "product_mix", "median_psf", "score", "trade_partners"]].to_string()[:3000])
print(t.groupby("trade").head(3)[["trade", "contractor", "new_build_sites", "builders_served"]].to_string())
print(cov.head(12).to_string())
