"""SOP 3 underwriting: cost every strategy for one lot with the same cost library, and report the most you can pay.

  python -m hub.underwrite 2826049121                  (purchase price = the screen's likely price)
  python -m hub.underwrite 2826049121 --price 900000
Needs the screen and comps for the lot (python -m hub.screen <pin>; python -m hub.comps <pin>).
Writes data/hub/underwrite/<pin>.json and <pin>.md.

Strategies: renovate and sell, renovate and rent (BRRRR), house hack with a backyard cottage, split and sell lots,
build to sell (keep the house, or clear the lot), build to rent. Each runs in three cases: base (hired builder),
owner-builder, and stress (values -10%, hard cost +$30/sf, permits +6 months, rates +1 point).
Criteria come from config.CRITERIA, costs from config.COSTS, rates from FRED on the day.
"""
import argparse, json, math, os, re

from .config import BUILD_EXCEPTION as X, CRITERIA as K, COSTS as C, HUB
from .rules import SHO_NR
from .rates import rates

CASES = {"base": dict(label="Base (hired builder)", hard=K["hard_cost_hired_sf"], vadj=1.0, extra=0, radd=0.0),
         "owner": dict(label="Owner-builder", hard=K["hard_cost_owner_sf"], vadj=1.0, extra=0, radd=0.0),
         "stress": dict(label="Stress", hard=K["hard_cost_hired_sf"] + 30, vadj=0.90, extra=6, radd=0.01)}


# ---------- money helpers ----------
def pmt(loan, rate, years=30):
    r = rate / 12; n = years * 12
    return loan * r / (1 - (1 + r) ** -n) if loan > 0 else 0.0


def reet(p, local=0.005):
    """Washington graduated real estate excise tax (2023 thresholds) plus the 0.5% local tax Seattle and Shoreline levy"""
    tax, lo = 0.0, 0
    for hi, r in ((525_000, .011), (1_525_000, .0128), (3_025_000, .0275), (1e18, .03)):
        if p > lo: tax += (min(p, hi) - lo) * r
        lo = hi
    return tax + p * local


def sell_net(p, commission=None):
    return p * (1 - (C["sale_commission"] if commission is None else commission) - C["sale_closing"]) - reet(p)


def money(v):
    return ("-" if v < 0 else "") + f"${abs(v):,.0f}" if isinstance(v, (int, float)) else "n/a"


def solve(fn, lo=0, hi=6e6):
    """largest price where fn(price) >= 0 (fn falls as price rises), rounded down to $1,000 so it still meets the bar"""
    if fn(lo) < 0: return None
    for _ in range(50):
        mid = (lo + hi) / 2
        if fn(mid) >= 0: lo = mid
        else: hi = mid
    return math.floor(lo / 1000) * 1000


def noi_month(rent, value, kind, management=True, tax=True):
    """monthly net operating income: rent less vacancy, upkeep, management, property tax and insurance.
    tax=False for rent while a project waits: the lot's tax is already a holding cost"""
    return (rent * (1 - C["vacancy"] - C["upkeep"] - (C["management"] if management else 0))
            - (value * C["tax"] / 12 if tax else 0) - C["insurance_yr"][kind] / 12)


# ---------- the lot ----------
class Lot:
    def __init__(self, pin, price=None, build=None):
        sc = json.load(open(os.path.join(HUB, "screens", f"{pin}.json")))
        cp = json.load(open(os.path.join(HUB, "comps", f"{pin}.json")))
        self.pin, self.address, self.city, self.zone = pin, sc["address"], sc["city"], sc["zone"]
        f = sc["facts"]; r = sc["rules"]
        self.lot = f.get("lot_sf") or r["lot_sf"]; self.house_sf = f.get("house_sf") or 0
        self.cond, self.yb, self.oil = f.get("condition") or 3, f.get("year_built") or 1950, f.get("oil_heat")
        self.likely = sc["quick"].get("likely_price"); self.price = price or self.likely
        self.homes = r["homes"] if isinstance(r["homes"], int) else int((re.search(r"\d+", str(r["homes"])) or [4])[0])
        # a zone minimum ("at least N") is kept apart from the cap: "no maximum" sets the cap to a placeholder that only homes_on's bulk limit may replace
        m_min = re.search(r"at least (\d+)", str(r["homes"]))
        self.min_homes = int(m_min.group(1)) if m_min else 0
        if "no maximum" in str(r["homes"]): self.homes = 10_000        # no cap (Shoreline NR1, MUR): homes_on (bulk) decides
        self.mur = (self.zone or "").upper().startswith("MUR")
        if self.mur and not self.min_homes and self.homes < 10_000: self.min_homes = self.homes   # MUR minimum given as a bare number
        # your own build: units and square feet, per unit or in total (None = the estimate)
        b = build or {}
        units, sf = b.get("units"), b.get("sf")
        self.ov = dict(units=round(units) if units and units > 0 else None, sf=float(sf) if sf and sf > 0 else None,
                       total=b.get("mode") == "total") if (units and units > 0) or (sf and sf > 0) else None
        self.split = r.get("split_lots") or 1
        self.frontages = 2 if sc.get("site", {}).get("corner") else 1
        self.trees = any(c["check"] == "Large trees" and "arborist" in c["detail"] for c in sc["checks"])
        self.flags = [c["check"] for c in sc["checks"] if c["status"] != "ok"] + (["Zone not modelled"] if "Zone not modelled yet" in r.get("notes", []) else [])
        self.link_ft = sc.get("site", {}).get("link_ft")
        self.p = {g["product"]: g for g in cp["products"] if "error" not in g}
        self.house = bool(self.house_sf) and "renovated" in self.p          # False on a vacant lot: no renovation, no house to keep
        self.city_c = C["city"].get(self.city, C["city"]["Seattle"])
        rt = rates()
        self.r30 = rt["MORTGAGE30US"]["pct"] / 100; self.prime = rt["DPRIME"]["pct"] / 100
        self.rate_note = f"30-year {rt['MORTGAGE30US']['pct']}% ({rt['MORTGAGE30US']['date']}), prime {rt['DPRIME']['pct']}% ({rt['DPRIME']['date']}), FRED"

    def value(self, product, case): return self.p[product]["base"] * CASES[case]["vadj"] if product in self.p else None
    def rent(self, product): return (self.p.get(product, {}).get("rents") or {}).get("base")
    def rent_waiting(self, product):
        """rent while a project waits: the rental comps, else the rent Zestimate, else HUD's fair-market rent"""
        r = self.p.get(product, {}).get("rents") or {}
        return r.get("base") or r.get("zestimate") or r.get("hud") or 0
    def sf(self, product): return self.p[product]["subject"]["sf"]

    def rehab(self):
        per = C["rehab_sf"].get(int(self.cond), 65) * (C["rehab_pre1940"] if self.yb < 1940 else 1)
        return (max(C["rehab_min"], self.house_sf * per) + (C["oil_tank"] if self.oil else 0)) * (1 + C["hard_contingency"])

    def house_on(self, area, case):
        """renovated house value on a smaller parent lot, using the market's lot-size rate from the comps"""
        v = self.value("renovated", case)
        k = self.p["renovated"]["rates"]["pct"].get("ln_lot", 0) / 100
        return v * (area / self.lot) ** k

    def land_lot(self, area, case):
        """value of a vacant parent lot: the lower of $/buildable home and $/sf from the land comps"""
        L = self.p.get("land")
        if not L: return None
        homes = max(int(area // 1250), 4) if self.city == "Seattle" else 4
        return min(L["per_home"] * homes, L["per_sf"] * area) * CASES[case]["vadj"]

    def homes_on(self, area, unit_sf):
        """homes a parent lot takes. Seattle NR: density (1 per 1,250 sf, at least 4) and floor area (FAR 1.6), whichever is less.
        Shoreline NR (SMC 20.50.020, no FAR): its own count per lot or per sq ft, the transit figures within 1/2 mile of Link; NR1 has no
        maximum, so three-storey townhomes on half the lot (its hardscape cap). Shoreline MUR: no density cap; three-storey townhomes on
        55% of the lot, and never below the zone minimum"""
        if self.mur: return max(math.ceil(self.min_homes * area / self.lot), int(0.55 * area // (unit_sf / 3)))
        z = (self.zone or "").upper()
        if self.city == "Shoreline" and z in SHO_NR:
            per, sf, tper, tsf = SHO_NR[z][:4]
            if per is None: return int(0.5 * area // (unit_sf / 3))
            if tper and self.link_ft is not None and self.link_ft <= 2640: per, sf = tper, tsf
            return max(per, int(area // sf))
        return max(0, min(max(int(area // 1250), 4), int(1.6 * area // unit_sf)))

    def cons_rate(self, case): return self.prime + C["spread"]["construction_over_prime"] + CASES[case]["radd"]
    def dscr_rate(self, case): return self.r30 + C["spread"]["dscr_over_30y"] + CASES[case]["radd"]


# ---------- shared pro forma pieces ----------
def finance(base, gross, land, months, draw_months, sale_months, rate):
    """construction / hard-money loan: 90% of cost, capped at 85% of finished value; land drawn at close, the rest over the work"""
    loan = min(K["construction_ltc"] * base, K["construction_ltv"] * gross)
    land_draw = min(loan, K["construction_ltc"] * land)
    interest = land_draw * rate * months / 12 + (loan - land_draw) * rate * (draw_months * .55 + sale_months * .9) / 12 + loan * C["points"]
    return loan, interest


def hold(L, case, value, rent_noi, debt, cash_in):
    """refinance into a DSCR hold loan: 75% of value, NOI covering payments 1.30x, and never more than the debt plus your own cash (no equity stripping)"""
    rate = L.dscr_rate(case)
    by_dscr = max(0, rent_noi) / K["hold_dscr"] / pmt(1, rate)
    refi = min(K["hold_ltv"] * value, by_dscr, debt + cash_in)
    pay = pmt(refi, rate)
    return dict(refi=round(refi), rate=round(100 * rate, 2), payment=round(pay), noi=round(rent_noi), cash_flow=round(rent_noi - pay),
                dscr=round(rent_noi / pay, 2) if pay else None, cash_left_in=round(max(0, debt + cash_in - refi)), limited_by=
                "debt service cover" if by_dscr < min(K["hold_ltv"] * value, debt + cash_in) else ("75% of value" if K["hold_ltv"] * value < debt + cash_in else "your own capital"))


def result(name, kind, plan, lines, gross, base, loan, interest, months, proceeds=None, extra=None):
    cost = base + interest
    out = dict(name=name, kind=kind, plan=plan, lines={k: round(v) for k, v in lines.items() if v}, gross=round(gross), cost=round(cost), loan=round(loan),
               interest=round(interest), cash_in=round(base - loan), months=months)
    if proceeds is not None:
        net = proceeds - cost
        out.update(proceeds=round(proceeds), net=round(net), roc=round(100 * net / cost, 1))
    out.update(extra or {})
    return out


def acquisition(L, price, months):
    return {"Purchase": price, "Closing and title (1%)": price * C["closing"], "Property tax while held": price * C["tax"] * months / 12}


# ---------- strategies: each is f(L, price, case) -> result ----------
def renovate(L, price, case, sell=True):
    if not L.house: return None
    m = 1 + C["rehab_months"] + CASES[case]["extra"] // 3
    lines = acquisition(L, price, m + (C["months"]["sale"] if sell else 0))
    lines["Renovation (incl. 7% contingency)"] = L.rehab()
    v = L.value("renovated", case); base = sum(lines.values())
    loan, interest = finance(base, v, price * (1 + C["closing"]), m + (C["months"]["sale"] if sell else 0), C["rehab_months"], C["months"]["sale"] if sell else 0, L.cons_rate(case))
    plan = f"Renovate the {L.house_sf:,} sf house ({C['rehab_months']} months)"
    if sell:
        return result("Renovate and sell", "sell", plan + ", then sell", lines, v, base, loan, interest, m + C["months"]["sale"], sell_net(v))
    rent = L.rent("renovated")
    if not rent: return None
    n = noi_month(rent, v, "house")
    r = result("Renovate and rent (BRRRR)", "hold", plan + ", rent it, refinance", lines, v, base, loan, interest, m)
    h = hold(L, case, v, n, loan + interest, base - loan)
    r.update(rent=round(rent), hold=h, keeper=keeper(rent, h, v, [("house", 1)]))
    return r


def keeper(rent, h, value, units):
    """keeper rent test: rent covers the loan payment, property tax, insurance and $500 a month per home"""
    homes = sum(n for _, n in units)
    return rent >= h["payment"] + value * C["tax"] / 12 + sum(C["insurance_yr"][k] * n for k, n in units) / 12 + K["keeper_cushion_mo"] * homes


def house_hack(L, price, case):
    """live in the renovated house, build a backyard cottage and rent it; owner-occupied loan with 5% down"""
    if "cottage" not in L.p or L.lot < 5000 or not L.rent("cottage") or not L.rent("renovated"): return None
    cot = C["cottage"]; hard = cot["sf"] * cot["hard_sf"] * (1 + C["hard_contingency"]); soft = cot["soft"] * (1 + C["soft_contingency"])
    lines = {"Purchase": price, "Closing and title (1%)": price * C["closing"], "Renovation (incl. 7% contingency)": L.rehab(),
             "Backyard cottage, build": hard, "Backyard cottage, design, permit and fees": soft}
    total = sum(lines.values()); rate = L.r30 + C["spread"]["owner_over_30y"] + CASES[case]["radd"]
    loan = total * (1 - C["owner_down"]); v = L.value("renovated", case) + L.value("cottage", case)
    pay = pmt(loan, rate) + loan * C["pmi"] / 12 + v * C["tax"] / 12 + (C["insurance_yr"]["house"] + C["insurance_yr"]["cottage"]) / 12
    cot_rent = L.rent("cottage") * CASES[case]["vadj"]
    live_cost = pay - cot_rent * (1 - C["vacancy"] - C["upkeep"])
    house_rent = L.rent("renovated") * CASES[case]["vadj"]
    both = noi_month(house_rent, L.value("renovated", case), "house") + noi_month(cot_rent, L.value("cottage", case), "cottage")
    return result("House hack with a backyard cottage", "live", f"Live in the renovated house; build a {cot['sf']} sf cottage and rent it; owner-occupied loan, {round(100 * C['owner_down'])}% down",
                  lines, v, total, loan, 0, 1 + C["rehab_months"],
                  extra=dict(rate=round(100 * rate, 2), monthly_payment=round(pay), cottage_rent=round(cot_rent), cost_to_live=round(live_cost),
                             after_move_out=dict(rent=round(house_rent + cot_rent), noi=round(both), cash_flow=round(both - pay))))


def split_sell(L, price, case, keep_house=False):
    k = L.split
    if k < 2 or "land" not in L.p or (keep_house and not L.house): return None
    area = L.lot / k; months = C["months"]["design"] + L.city_c["permit_months"] + CASES[case]["extra"] + C["months"]["sale"]
    lines = acquisition(L, price, months)
    if L.house: lines["Renovation (incl. 7% contingency)"] = L.rehab()
    lines["Short plat: fees, survey, legal, recording"] = C["plat"]["short"] + C["plat_per_lot"] * k
    lot_v = L.land_lot(area, case); house_v = L.house_on(area, case) if L.house else lot_v     # a vacant parent lot is one more lot to sell
    gross = house_v + (k - 1) * lot_v; base = sum(lines.values())
    loan, interest = finance(base, gross, price * (1 + C["closing"]), months, C["rehab_months"] if L.house else 0, C["months"]["sale"], L.cons_rate(case))
    lots_net = (k - 1) * sell_net(lot_v, commission=0.03)
    if not L.house:
        return result("Split and sell", "sell", f"Short plat the vacant lot into {k} lots of about {area:,.0f} sf; sell all {k}", lines, gross, base, loan,
                      interest, months, k * sell_net(lot_v, commission=0.03), extra=dict(lot_value=round(lot_v), house_value=0, interim_rent=0))
    plan = f"Short plat into {k} lots of about {area:,.0f} sf; renovate the house on its lot; sell {k - 1} vacant lot{'s' if k > 2 else ''}"
    # the house is rented while the plat is in review
    interim = noi_month(L.rent_waiting("renovated"), house_v, "house", tax=False) * (months - C["rehab_months"] - C["months"]["sale"])
    if not keep_house:
        return result("Split and sell", "sell", plan + " and the house", lines, gross, base, loan, interest, months, sell_net(house_v) + lots_net + interim,
                      extra=dict(lot_value=round(lot_v), house_value=round(house_v), interim_rent=round(interim)))
    if not L.rent("renovated"): return None
    debt = loan + interest - lots_net - interim
    n = noi_month(L.rent("renovated"), house_v, "house")
    h = hold(L, case, house_v, n, max(0, debt), 0)
    r = result("Split, sell the lots, keep the house", "hold", plan + "; keep the house as a rental", lines, gross, base, loan, interest, months,
               extra=dict(lot_value=round(lot_v), house_value=round(house_v), interim_rent=round(interim)))
    r.update(hold=h, debt_after_lot_sales=round(debt), cash_needed_at_refi=round(max(0, debt - h["refi"])), rent=round(L.rent("renovated")),
             keeper=keeper(L.rent("renovated"), h, house_v, [("house", 1)]))
    return r


def build(L, price, case, keep_house=True, sell=True):
    """townhomes on the parent lots; keep and renovate the house on its own lot, or clear the whole lot"""
    if "townhome" not in L.p or (keep_house and (L.mur or not L.house)): return None
    demo = not keep_house and L.house_sf > 0
    c = CASES[case]; th_sf = L.sf("townhome"); cc = L.city_c
    if keep_house:
        k = max(L.split, 2); area = L.lot / k
        n = (k - 1) * L.homes_on(area, th_sf); house_v = L.house_on(area, case)
    else:
        n = L.homes_on(L.lot, th_sf) if L.mur else min(L.homes, L.homes_on(L.lot, th_sf)); house_v = 0   # MUR: no cap, bulk decides
    subj_sf = th_sf
    if L.ov:                                  # your build replaces the estimate: units first, then sq ft per unit or the total split across them
        if L.ov["units"]: n = L.ov["units"]
        if L.ov["sf"]: th_sf = L.ov["sf"] / n if L.ov["total"] else L.ov["sf"]
    if n < (1 if L.ov and L.ov["units"] else 2): return None
    months = C["months"]["design"] + cc["permit_months"] + c["extra"] + C["months"]["build"] + C["months"]["sale"]
    lines = acquisition(L, price, months)
    if keep_house: lines["Renovation (incl. 7% contingency)"] = L.rehab()
    street = cc["street"][1] if L.frontages > 1 else cc["street"][0]
    hard = (n * th_sf * c["hard"] + C["site"] + C["site_per_home"] * n + street + (C["demolition"] if demo else 0)) * (1 + C["hard_contingency"])
    lines[f"Build {n} townhomes of {th_sf:,.0f} sf at ${c['hard']}/sf, site, street ({L.frontages} frontage{'s' if L.frontages > 1 else ''}), {'demolition, ' if demo else ''}7% contingency"] = hard
    soft = (n * (C["design_per_home"] + cc["permit"] + cc["utility"] + C["misc_per_home"]) + C["studies"] + C["legal"] + C["plat"]["unit_lot"] + C["plat_per_lot"] * n) * (1 + C["soft_contingency"])
    lines["Design, permits, utility and impact fees, studies, unit-lot plat, legal, 10% contingency"] = soft
    lines["Builder's risk insurance"] = hard * C["builders_risk"]
    th_v = L.value("townhome", case)
    if th_sf != subj_sf:                      # a different home size: scale the comps' value by their size rate (ln_sf), else by $/sf
        ks = ((L.p["townhome"].get("rates") or {}).get("pct") or {}).get("ln_sf"); ks = ks / 100 if ks else 1
        th_v *= (th_sf / subj_sf) ** ks
    gross = n * th_v + house_v; base = sum(lines.values())
    loan, interest = finance(base, gross, price * (1 + C["closing"]), months, C["months"]["build"], C["months"]["sale"], L.cons_rate(case))
    # rent the existing house while designing and permitting (and during the build when it is kept)
    rent_m = (C["months"]["design"] + cc["permit_months"] + c["extra"]) + (C["months"]["build"] if keep_house else 0)
    if keep_house: interim = noi_month(L.rent_waiting("renovated"), house_v, "house", tax=False) * (rent_m - C["rehab_months"])
    elif L.house_sf: interim = noi_month(L.rent_waiting("asis"), L.value("asis", case) or price, "house", tax=False) * rent_m
    else: interim = 0         # nothing to rent on a vacant lot; its tax is already in the holding costs
    plan = (f"Short plat into {k} lots; keep and renovate the house on one; build {n} townhomes on the rest" if keep_house
            else f"Clear the lot and build {n} townhomes" if L.house_sf else f"Build {n} townhomes on the vacant lot")
    name = ("Build to sell" if sell else "Build to rent") + (", keep the house" if keep_house else ", clear the lot")
    build_cost = hard + soft + lines["Builder's risk insurance"]       # the homes alone: no land, renovation, tax or financing
    extra = dict(units=n, unit_sf=th_sf, unit_value=round(th_v), house_value=round(house_v), interim_rent=round(interim), build_cost=round(build_cost))
    if sell:
        return result(name, "sell", plan + (", sell all" if keep_house else ", sell them"), lines, gross, base, loan, interest, months,
                      n * sell_net(th_v) + (sell_net(house_v) if keep_house else 0) + interim, extra=extra)
    if not L.rent("townhome") or (keep_house and not L.rent("renovated")): return None
    m_hold = months - C["months"]["sale"]
    rent_noi = n * noi_month(L.rent("townhome"), th_v, "townhome") + (noi_month(L.rent("renovated"), house_v, "house") if keep_house else 0)
    r = result(name, "hold", plan + ", keep and rent them", lines, gross, base, loan, interest * m_hold / months, m_hold, extra=extra)
    debt = loan + interest * m_hold / months - interim
    h = hold(L, case, gross, rent_noi, debt, base - loan)
    rent = n * L.rent("townhome") + (L.rent("renovated") if keep_house else 0)
    r.update(hold=h, rent=round(rent), keeper=keeper(rent, h, gross, [("townhome", n)] + ([("house", 1)] if keep_house else [])))
    return r


STRATEGIES = [("reno_sell", lambda L, p, c: renovate(L, p, c, True)), ("brrrr", lambda L, p, c: renovate(L, p, c, False)),
              ("house_hack", house_hack), ("split_sell", lambda L, p, c: split_sell(L, p, c, False)),
              ("split_keep", lambda L, p, c: split_sell(L, p, c, True)), ("build_keep", lambda L, p, c: build(L, p, c, True, True)),
              ("build_clear", lambda L, p, c: build(L, p, c, False, True)), ("rent_keep", lambda L, p, c: build(L, p, c, True, False))]


# ---------- the most you can pay ----------
def max_prices(L, fn, case):
    """highest purchase price that still meets each bar"""
    out = {}
    def r(p): return fn(L, p, case)
    out["rule_70"] = solve(lambda p: K["rule70_high"] * r(p)["gross"] - r(p)["cost"])
    out["rule_65"] = solve(lambda p: K["rule70_low"] * r(p)["gross"] - r(p)["cost"])
    if r(L.price)["kind"] == "sell":
        out["net_250k"] = solve(lambda p: r(p)["net"] - K["profit_min_net"])        # the $250k target, shown beside the bar
        out["roc_20"] = solve(lambda p: r(p)["net"] - K["profit_min_roc"] * r(p)["cost"])
        need = [out["roc_20"]] + ([out["net_250k"]] if K["profit_net_required"] else [])
        out["profit_bar"] = None if None in need else min(need)      # 20% on cost is required; $250k only when profit_net_required
        caps = [x for x in (out["rule_70"], out["profit_bar"]) if x is not None]
        out["ceiling"] = min(caps) if len(caps) == 2 else None
    else:
        out["ceiling"] = out["rule_70"]      # rentals: the 70% rule; the keeper test is reported pass / fail at the price
    return out


def build_exception(L, fn):
    """the new-build exception to the 70% rule (config BUILD_EXCEPTION): the highest price that keeps a strong location, the higher
    margin and less development risk, or None with the tests that failed"""
    th = L.p.get("townhome"); psf = round(th["base"] / th["subject"]["sf"]) if th else 0
    near = L.link_ft is not None and L.link_ft <= X["link_ft_max"]
    tests = dict(location=psf >= X["townhome_sf_min"] or near, risk=not [f for f in L.flags if f in X["risk_flags"]])
    why = [f"new townhomes ${psf}/sf" + (f", Link station {L.link_ft:,} ft" if L.link_ft is not None else ", no Link station within 2 mi"),
           "risk flags: " + (", ".join(f.lower() for f in L.flags if f in X["risk_flags"]) or "none")]
    r = lambda p, case="base": fn(L, p, case)
    caps = [solve(lambda p: r(p)["net"] - X["net_min"]), solve(lambda p: r(p)["net"] - X["roc_min"] * r(p)["cost"]),
            solve(lambda p: r(p, "stress")["net"] - X["stress_net_min"])]
    price = min(caps) if None not in caps else None
    tests.update(margin=caps[0] is not None and caps[1] is not None, stress=caps[2] is not None)
    why.append(f"${X['net_min'] / 1000:,.0f}k and {round(100 * X['roc_min'])}% on cost up to {money(min(caps[:2]))}" if tests["margin"] else "the margin bar fails at any price")
    why.append(f"stress case breaks even up to {money(caps[2])}" if tests["stress"] else "the stress case loses money at any price")
    ok = all(tests.values()) and bool(price)
    return dict(ceiling=price if ok else None, tests=tests, why=why, price_at_tests=price)


def underwrite(pin, price=None, build=None):
    L = Lot(pin, price, build)
    out = dict(pin=pin, address=L.address, city=L.city, zone=L.zone, lot=L.lot, price=L.price, likely=L.likely, rates=L.rate_note,
               criteria={k: K[k] for k in ("profit_min_net", "profit_min_roc", "profit_net_required", "rule70_low", "rule70_high", "keeper_cushion_mo", "construction_ltc",
                                           "construction_ltv", "hold_ltv", "hold_dscr")},
               cases={k: v["label"] for k, v in CASES.items()}, strategies=[], notes=[], build=L.ov)
    if L.ov: out["notes"].append("Your build: " + (f"{L.ov['units']} townhomes" if L.ov["units"] else "the estimated count")
                                 + (f", {L.ov['sf']:,.0f} sf {'in total' if L.ov['total'] else 'each'}" if L.ov["sf"] else ", the comps' home size")
                                 + "; home values scaled from the comps by size")
    if L.mur: out["notes"].append(f"{L.zone} expects apartments or stacked flats at its minimum density, with affordable units; the townhome strategies here are a floor, and multifamily underwriting is not built yet")
    if L.trees: out["notes"].append("Large trees on the lot: an arborist report may shrink the buildable area; unit counts assume it does not")
    for key, fn in STRATEGIES:
        base = fn(L, L.price, "base")
        if base is None: continue
        s = dict(key=key, cases={c: fn(L, L.price, c) for c in CASES})
        s["max"] = {c: max_prices(L, fn, c) for c in ("base", "owner")}
        if key.startswith("build") and base["kind"] == "sell":
            ex = build_exception(L, fn); s["exception"] = ex
            if ex["ceiling"] and ex["ceiling"] > max(s["max"]["base"]["ceiling"] or 0, 0.5 * (L.likely or 0)):     # under half the likely price is no offer
                out["notes"].append(f"{base['name']}: new-build exception to the 70% rule up to {money(ex['ceiling'])} ({'; '.join(ex['why'])}); needs your sign-off")
        out["strategies"].append(s)
    # sensitivity on the best sale strategy: purchase price x finished values, and hard cost +/- $30/sf
    sells = [s for s in out["strategies"] if s["cases"]["base"]["kind"] == "sell"]
    if sells:
        best = max(sells, key=lambda s: s["cases"]["base"]["net"]); fn = dict(STRATEGIES)[best["key"]]
        grid = {}
        for vadj in (0.90, 0.95, 1.00, 1.05):
            CASES["_s"] = dict(CASES["base"], vadj=vadj)
            grid[f"{round(100 * (vadj - 1)):+d}%"] = {f"{p:,.0f}": fn(L, p, "_s")["net"] for p in (round(L.price * f, -4) for f in (0.8, 0.9, 1.0, 1.1))}
        out["sensitivity"] = dict(strategy=best["cases"]["base"]["name"], net_by_value_and_price=grid)
        builds = [s for s in sells if s["key"].startswith("build")]
        if builds:
            bb = max(builds, key=lambda s: s["cases"]["base"]["net"]); fb = dict(STRATEGIES)[bb["key"]]; hard = {}
            for d in (-30, 0, 30):
                CASES["_s"] = dict(CASES["base"], hard=CASES["base"]["hard"] + d)
                hard[f"${CASES['base']['hard'] + d}/sf"] = fb(L, L.price, "_s")["net"]
            out["sensitivity"].update(hard_strategy=bb["cases"]["base"]["name"], net_by_hard_cost=hard)
        CASES.pop("_s")
    d = os.path.join(HUB, "underwrite"); os.makedirs(d, exist_ok=True)
    json.dump(out, open(os.path.join(d, f"{pin}.json"), "w"), indent=1, default=str)
    open(os.path.join(d, f"{pin}.md"), "w", encoding="utf-8").write(markdown(out))
    return out


def label(b):
    """strategy name; a build also names its homes and what they cost to build"""
    if not b.get("build_cost"): return b["name"]
    return (f"{b['name']}: {b['units']} townhome{'s' if b['units'] > 1 else ''} of {b['unit_sf']:,.0f} sf" + (" + the house" if b.get("house_value") else "")
            + f", build cost {money(b['build_cost'])} ({money(b['build_cost'] / b['units'])} a home)")


def markdown(o):
    m = money
    cr = o["criteria"]
    L = [f"# Underwriting · {o['address']}, {o['city']}", "",
         f"PIN {o['pin']} · zone {o['zone']} · lot {o['lot']:,} sf · priced at {m(o['price'])} (likely price {m(o['likely'])}) · rates: {o['rates']}", "",
         (f"Bars: at least {round(100 * cr['profit_min_roc'])}% on cost and net {m(cr['profit_min_net'])} for sales; " if cr.get("profit_net_required") else
          f"Bars: at least {round(100 * cr['profit_min_roc'])}% on cost for sales (net {m(cr['profit_min_net'])} is a target, not a requirement); ")
         + "purchase plus all work at most "
         f"{round(100 * cr['rule70_low'])}-{round(100 * cr['rule70_high'])}% of finished value; rentals keep rent above payment, tax, insurance and "
         f"{m(cr['keeper_cushion_mo'])} a month, on a hold loan of {round(100 * cr['hold_ltv'])}% of value at {cr['hold_dscr']}x debt-service cover.", ""]
    L += [f"- {n}" for n in o["notes"]] + ([""] if o["notes"] else [])
    L += ["## Results at the asking price", "", "| Strategy | Finished value | All-in cost | Net profit / monthly cash flow | On cost | Your cash in | Months | Owner-builder | Stress |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for s in o["strategies"]:
        b, ob, st = s["cases"]["base"], s["cases"]["owner"], s["cases"]["stress"]
        if b["kind"] == "sell":
            L.append(f"| {label(b)} | {m(b['gross'])} | {m(b['cost'])} | **{m(b['net'])}** | {b['roc']}% | {m(b['cash_in'])} | {b['months']} | {m(ob['net'])} | {m(st['net'])} |")
        elif b["kind"] == "hold":
            h = b["hold"]
            L.append(f"| {label(b)} | {m(b['gross'])} | {m(b['cost'])} | **{m(h['cash_flow'])}/mo** (DSCR {h['dscr']}) | | {m(b['cash_in'])}, {m(h['cash_left_in'])} left in | {b['months']} | "
                     f"{m(ob['hold']['cash_flow'])}/mo, {m(ob['hold']['cash_left_in'])} left in | {m(st['hold']['cash_flow'])}/mo, {m(st['hold']['cash_left_in'])} left in |")
        else:
            L.append(f"| {b['name']} | {m(b['gross'])} | {m(b['cost'])} | costs you **{m(b['cost_to_live'])}/mo** to live there | | {m(b['cash_in'])} | {b['months']} | | {m(st['cost_to_live'])}/mo |")
    L += ["", "## The most you can pay", "", "| Strategy | 70% rule | 65% rule | $250k net (target) | 20% on cost | Ceiling (base) | Ceiling (owner-builder) |", "| --- | --- | --- | --- | --- | --- | --- |"]
    n = lambda v: m(v) if v is not None else "fails at any price"
    for s in o["strategies"]:
        b, x, xo = s["cases"]["base"], s["max"]["base"], s["max"]["owner"]
        L.append(f"| {label(b)} | {n(x['rule_70'])} | {n(x['rule_65'])} | {n(x.get('net_250k')) if b['kind'] == 'sell' else ''} | {n(x.get('roc_20')) if b['kind'] == 'sell' else ''} | "
                 f"**{n(x['ceiling'])}** | {n(xo['ceiling'])} |")
    L += ["", "Ceiling = the lower of the 70% rule and 20% on cost" + (" and $250k net" if cr.get("profit_net_required") else
          "; the $250k column is the most you can pay and still net the $250k target, which is not required") + ". For rentals, the 70% rule. "
          "Open at or below the 65% figure; a price above the ceiling fails the criteria: re-price it or walk.", ""]
    if o.get("offers"):       # written by hub.structure once the offer menu is priced
        f = o["offers"]
        L += ["## The offers, each with its own financing", "",
              f"Plan: {f['strategy']}. Each offer is underwritten at its own price with its own financing. B and C can pay more than the ceiling "
              "above, which assumes a hard-money loan, because cheaper money leaves the same profit"
              + (" (priced under the new-build exception, so the 70% test is not the limit)" if f.get("exception") else "") + ".", "",
              "| Offer | Price | Financing | All-in cost | Net profit | On cost | All-in cost / finished value | Months |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
        L += [f"| **{x['code']}** | {m(x['price'])} | {x['financing']} | {m(x['cost'])} | **{m(x['net'])}** | {x['roc']}% | {x['share']}% | {x['months']} |" for x in f["options"]]
        L.append("")
    for s in o["strategies"]:
        b = s["cases"]["base"]
        L += [f"### {b['name']}", "", b["plan"] + ".", "", "| Cost line | Amount |", "| --- | --- |"]
        L += [f"| {k} | {m(v)} |" for k, v in b["lines"].items()]
        if b.get("interest"): L.append(f"| Loan interest and points ({m(b['loan'])} loan) | {m(b['interest'])} |")
        L.append(f"| **All-in cost** | **{m(b['cost'])}** |")
        if b["kind"] == "sell":
            L += ["", f"Sells for {m(b['gross'])}" + (f" ({b['units']} × {m(b['unit_value'])}" + (f" + house {m(b['house_value'])}" if b.get("house_value") else "") + ")" if b.get("units") else "")
                  + (f" (house {m(b['house_value'])} + lots at {m(b['lot_value'])} each)" if b.get("lot_value") else "")
                  + f"; after commission, closing and excise tax{' and with ' + m(b['interim_rent']) + ' of rent while waiting' if b.get('interim_rent') else ''}: {m(b['proceeds'])}. "
                  + f"Net {m(b['net'])}, {b['roc']}% on cost, over {b['months']} months."]
        elif b["kind"] == "hold":
            h = b["hold"]
            L += ["", f"Rent {m(b['rent'])}/mo; net operating income {m(h['noi'])}/mo. Refinance {m(h['refi'])} at {h['rate']}% (limited by {h['limited_by']}): "
                  f"payment {m(h['payment'])}/mo, cash flow **{m(h['cash_flow'])}/mo**, debt-service cover {h['dscr']}, your cash left in {m(h['cash_left_in'])}."
                  + (f" Keeper test (rent covers payment, tax, insurance + {m(o['criteria']['keeper_cushion_mo'])}): {'passes' if b['keeper'] else 'fails'}." if "keeper" in b else "")
                  + (f" After the lot sales {m(b['debt_after_lot_sales'])} of debt is left; the refinance covers all but {m(b['cash_needed_at_refi'])}." if "debt_after_lot_sales" in b else "")]
        else:
            L += ["", f"Loan {m(b['loan'])} at {b['rate']}%: {m(b['monthly_payment'])}/mo with mortgage insurance, tax and insurance. Cottage rent {m(b['cottage_rent'])}/mo. "
                  f"Living there costs you {m(b['cost_to_live'])}/mo. After you move out and rent both: {m(b['after_move_out']['rent'])}/mo rent, "
                  f"cash flow {m(b['after_move_out']['cash_flow'])}/mo on the same loan."]
        L.append("")
    if o.get("sensitivity"):
        sv = o["sensitivity"]; prices = list(next(iter(sv["net_by_value_and_price"].values())).keys())
        L += [f"## Sensitivity: {sv['strategy']}", "", "Net profit by purchase price (across) and finished values against the comps (down):", "",
              "| Values | " + " | ".join(f"${p}" for p in prices) + " |", "| --- " * (len(prices) + 1) + "|"]
        L += [f"| {k} | " + " | ".join(m(v) for v in row.values()) + " |" for k, row in sv["net_by_value_and_price"].items()]
        if sv.get("net_by_hard_cost"):
            L += ["", f"Hard cost, {sv['hard_strategy'].lower()}: " + ", ".join(f"{k} → net {m(v)}" for k, v in sv["net_by_hard_cost"].items()) + "."]
        L.append("")
    L += ["Costs: SOP 3 cost library (hub/config.py COSTS), from this month's studies; replace with builder bids. Values and rents: hub.comps. "
          "Rates: FRED on the day plus lender spreads in COSTS."]
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("pin"); ap.add_argument("--price", type=float)
    ap.add_argument("--units", type=int, help="your townhome count for the build plans (default: the estimate)")
    ap.add_argument("--sf", type=float, help="your square feet, per unit unless --sf-total")
    ap.add_argument("--sf-total", action="store_true", help="--sf is the total across all units")
    a = ap.parse_args()
    bld = dict(units=a.units, sf=a.sf, mode="total" if a.sf_total else "unit") if (a.units or a.sf) else None
    print(markdown(underwrite(a.pin, a.price, bld)))
