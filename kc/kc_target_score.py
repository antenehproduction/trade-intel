"""Target list, step 2: NR lots 7,000+ sf, long-term owners (no arm's-length sale in 20+ years), corner or alley,
scored with Thach Nguyen's 70% rule. Run with cwd = kit dir:  python kc/kc_target_score.py [target dir, default data/kc/target/]  (after kc_target_gather.py and kc_site_fit.py)
Writes <target dir>/targets.csv and targets.json.

70% rule: the most you can pay (max offer) = 70% x finished value - cost of the work.
Plans tested on each lot, best one kept:
  R  renovate the house (BRRRR / flip)
  K  renovate + build a 2 bd backyard cottage (DADU, 900 sf) when the lot has open yard
  S  short-plat: keep the house on a ~5,000 sf lot, sell the vacant rest (lot >= 10,000 sf and the open strip allows it)
Likely price today = 2026 assessed value x the ZIP's median sale-to-assessment ratio (arm's-length sales since 2025).
"""
import base64, gzip, json, math, os, sys
import numpy as np, pandas as pd

D = sys.argv[1] if len(sys.argv) > 1 else "data/kc/target/"
P = pd.read_pickle(D + "parcels.pkl"); S = pd.read_pickle(D + "sales.pkl")
TODAY = pd.Timestamp(os.environ.get("KC_TODAY") or pd.Timestamp.now().date()); LONG = TODAY - pd.DateOffset(years=20)
fit = json.loads(gzip.decompress(base64.b64decode(open("data/kc/county_out/s/fit.gz.txt").read())))
FIT = pd.DataFrame({k: fit[k] for k in fit}).set_index("pin")
P = P.join(FIT[["cov", "ce", "pos", "gs", "gf", "gr", "cor", "aly", "sch", "bus", "lrt"]])
P["av"] = P.av_land.fillna(0) + P.av_imps.fillna(0)
cand = set(P[P.zone.str.startswith("NR", na=False) & (P.lot >= 7000)].index)
va = []
for ch in pd.read_csv("data/kc_assessor/csv/EXTR_RPAcct_NoName.csv", dtype=str, encoding="latin-1", chunksize=300_000,
                      usecols=["Major", "Minor", "BillYr", "ApprLandVal", "ApprImpsVal"]):
    ch["pin"] = ch.Major.str.strip().str.zfill(6) + ch.Minor.str.strip().str.zfill(4); va.append(ch[ch.pin.isin(cand)])
V = pd.concat(va)
for c in ("BillYr", "ApprLandVal", "ApprImpsVal"): V[c] = pd.to_numeric(V[c], errors="coerce").fillna(0)
V["tot"] = V.ApprLandVal + V.ApprImpsVal
V = V[V.BillYr == V.groupby("pin").BillYr.transform("max")].sort_values("tot").groupby("pin").last()
P.loc[V.index, "av_land"] = V.ApprLandVal; P.loc[V.index, "av_imps"] = V.ApprImpsVal; P.loc[V.index, "av"] = V.tot

# ---------- calibration ----------
S = S[S.nb.fillna(0) >= 1].copy(); S["av"] = S.av_land + S.av_imps
s25 = S[(S.date >= "2025-01-01") & (S.av > 100_000)]
ratio = (s25.price / s25.av).groupby(s25.join(P[["zip"]], on="pin").zip).median()
RATIO_ALL = float((s25.price / s25.av).median())
print("sale / assessed by ZIP:", ratio.round(3).to_dict(), "all", round(RATIO_ALL, 3))
# renovated older houses = the after-repair comps
upd = S[(S.yb < 1990) & ((S.cond >= 4) | (S.yr_reno >= 2005)) & (S.sf >= 600) & (S.units <= 1)].copy()
upd["psf"] = upd.price / upd.sf
UX, UY = upd.lng.values, upd.lat.values
print("renovated-house comps:", len(upd), "median $/sf", round(upd.psf.median()))
KX = math.cos(math.radians(47.68)) * 69.17


def arv_house(lat, lng, sf, lot, land_rate):
    """after-repair value: up to 8 nearest renovated older houses of similar size (within 1 mi, else 1.5 mi), $/sf x size,
    adjusted for lot size; returns (value, comps used, median distance); fewer than 4 comps -> value None"""
    d = np.hypot((UX - lng) * KX, (UY - lat) * 69.05)
    size = (upd.sf.values >= sf * .65) & (upd.sf.values <= sf * 1.35)
    for radius in (1.0, 1.5):
        idx = np.where(size & (d <= radius))[0]
        if len(idx) >= 4: break
    if len(idx) < 4: return None, len(idx), None
    idx = idx[np.argsort(d[idx])][:8]
    c = upd.iloc[idx]
    base = float(np.percentile(c.psf, 40)) * sf   # 40th percentile: a clean rentable finish, not a luxury remodel
    lot_adj = (min(lot, 12_000) - float(np.median(c.lot))) * land_rate * .5
    return base + lot_adj, len(idx), float(np.median(d[idx]))


REHAB = {1: 120, 2: 95, 3: 65, 4: 30, 5: 15}      # $/sf of living area by condition (poor ... very good)
DADU_COST, DADU_ADD = 900 * 260 + 60_000, 420_000  # 900 sf 2 bd cottage at $260/sf + $60k soft; adds ~$420k of value
PLAT = 60_000                                       # short plat fees, survey, legal, recording

# ---------- funnel ----------
f = {}
x = P[P.zone.str.startswith("NR", na=False)]; f["NR zone (14 ZIPs)"] = len(x)
x = x[x.lot >= 7000]; f["lot 7,000+ sf"] = len(x)
x = x[(x.nb.fillna(0) >= 1) & (x.taxstat != "X") & ~x.use.str.contains("Vacant|Exempt|Church|School|Park|Utility", na=False)]; f["has a house (not vacant / exempt)"] = len(x)
multi = x[(x.nb > 1) | (x.units > 1)]
x = x[(x.nb == 1) & (x.units <= 1) & x.use.str.startswith("Single Family", na=False)]; f["one single-family house on the lot"] = len(x)
x = x[(x.yb < 2016) & (x.lot <= 43_560) & (x.sf <= 3_500)]; f["built before 2016, lot up to 1 acre, house up to 3,500 sf"] = len(x)
x = x[x.arm_date.isna() | (x.arm_date < LONG)]; f["long-term owner (no market sale in 20+ yrs)"] = len(x)
x = x[(x.cor == 1) | (x.aly == 1)]; f["corner or alley"] = len(x)
eca = x.steep | x.slide | x.wet
x = x[~eca]; f["no steep-slope, landslide or wetland flag"] = len(x)
x = x[x.av * x.zip.map(ratio).fillna(RATIO_ALL) <= 1_500_000]; f["likely price up to $1.5M (his no-luxury rule)"] = len(x)
print(f)

out, thin = [], []
for pin, r in x.iterrows():
    sf = max(r.sf, 400); lot = r.lot
    rate = (r.av_land / lot if lot else 0) * ratio.get(r.zip, RATIO_ALL)
    price = r.av * ratio.get(r.zip, RATIO_ALL)
    rehab = max(35_000, sf * REHAB.get(int(r.cond or 3), 65) * (1.1 if (r.yb or 2000) < 1940 else 1)) + (22_000 if r.oil else 0)
    arv_full, n, cd = arv_house(r.lat, r.lng, sf, lot, rate)
    if arv_full is None:
        thin.append(pin); continue
    plans = {"R": (arv_full, rehab, "Renovate & rent (BRRRR)")}
    open_ft = max(r.gs, r.gf, r.gr) if r.pos in ("S", "B", "F") else -1
    if r.pos in ("S", "B", "F") and (r["cov"] if pd.notna(r["cov"]) else 100) <= 35:
        plans["K"] = (arv_full + DADU_ADD, rehab + DADU_COST, "Renovate + backyard cottage")
    if lot >= 10_000 and open_ft >= 45:
        lot_b = lot - max(5_000, lot - open_ft * math.sqrt(lot) * .9)   # vacant part we can carve off (rough)
        lot_a = lot - lot_b
        if lot_b >= 5_000 and lot_a >= 5_000:
            arv_a, _, _ = arv_house(r.lat, r.lng, sf, lot_a, rate)
            if arv_a: plans["S"] = (arv_a + lot_b * rate * 1.1, rehab + PLAT, f"Split: keep house on {lot_a:,.0f} sf, sell {lot_b:,.0f} sf lot")
    best = max(plans, key=lambda k: .7 * plans[k][0] - plans[k][1])
    arv, cost, label = plans[best]
    mao = .7 * arv - cost
    out.append(dict(pin=pin, addr=r.addr, zip=r.zip, zone=r.zone, lot=int(lot), sf=int(r.sf), beds=int(r.beds), baths=round(r.baths, 2), yb=int(r.yb),
                    cond={1: "Poor", 2: "Fair", 3: "Average", 4: "Good", 5: "Very good"}.get(int(r.cond or 0), ""), oil=bool(r.oil),
                    corner=int(r.cor), alley=int(r.aly), pos=r.pos, open_ft=int(open_ft), cov=int(r["cov"]),
                    last_sale=r.arm_date.strftime("%Y-%m") if pd.notna(r.arm_date) else "", last_sale_price=int(r.arm_price) if pd.notna(r.arm_price) else 0,
                    last_xfer=r.xfer_date.strftime("%Y-%m") if pd.notna(r.xfer_date) else "", av=int(r.av), price=round(price, -3),
                    plan=best, plan_label=label, arv=round(arv, -3), work=round(cost, -3), mao=round(mao, -3), mao_pct=round(100 * mao / price, 1) if price else 0,
                    comps=n, comp_mi=round(cd, 2), lat=round(r.lat, 6), lng=round(r.lng, 6), mi=round(r.mi, 2),
                    flags=", ".join(k for k, v in (("topography", r.topo), ("power lines", r.power), ("traffic noise", r.noise),
                                                     ("next to school", (r.sch or 9999) < 300)) if v),
                    bus=int(r.bus), sch=int(r.sch)))
T = pd.DataFrame(out)
T["tier"] = np.select([T.mao_pct >= 100, T.mao_pct >= 85, T.mao_pct >= 75], ["Qualifies at market", "Qualifies at ≤15% off", "Stretch (15–25% off)"], "Fails")
T = T.sort_values("mao_pct", ascending=False)
T.to_csv(D + "targets.csv", index=False)
f["comparable sales found (4+ similar renovated houses within 1.5 mi)"] = len(T)
print("thin comps", len(thin), "| lots with 2+ buildings/units set aside", len(multi))
json.dump({"funnel": f, "thin": len(thin), "multi": len(multi), "ratio": ratio.round(3).to_dict(), "ratio_all": round(RATIO_ALL, 3), "comps": len(upd), "comp_psf": round(float(upd.psf.median())),
           "rows": T.to_dict("records")}, open(D + "targets.json", "w"), default=str)
print(T.tier.value_counts().to_dict())
print(T.groupby("plan").tier.value_counts().unstack(fill_value=0))
print(T.head(15)[["addr", "zip", "lot", "sf", "yb", "cond", "corner", "alley", "last_sale", "price", "arv", "work", "mao", "mao_pct", "plan"]].to_string())
