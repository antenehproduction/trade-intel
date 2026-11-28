"""Loan broker: which loan products can close each offer on a deal, what each costs, and why the others will not work.

  python -m hub.loans 2826049121
Needs the lot's screen, comps, underwriting and deal record (python -m hub.structure <pin>). Reads the product library
(hub/loan_products.json), your borrower profile (data/hub/borrower.json, optional) and any lender search results the
loan-broker agent saved (data/hub/loans/<pin>_lenders.json). Writes data/hub/loans/<pin>.json and <pin>.md.

Borrower profile (data/hub/borrower.json; every field optional, unknown fields become conditions instead of guesses):
  {"fico": 740, "completed_projects": 1, "cash": 200000, "will_occupy": false, "first_time_buyer": false, "veteran": false, "llc": true}
This is research, not a loan offer: terms are typical market terms; a lender's term sheet decides.
"""
import argparse, json, os

from .config import COSTS as C, HUB
from . import underwrite as U

LIB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "loan_products.json")
PURPOSE = {"reno_sell": "rehab", "brrrr": "rehab_hold", "house_hack": "owner_rehab", "split_sell": "split", "split_keep": "split",
           "build_keep": "build", "build_clear": "build", "rent_keep": "build_hold"}
QUESTIONS = ["Rate, points and every fee (origination, underwriting, draw and inspection fees, extension fees)",
             "Loan-to-cost and loan-to-finished-value limits for your experience level; is interest charged on the full loan or only on what is drawn",
             "Draw schedule: how the renovation or construction money is released, inspection turnaround",
             "Release price for each lot (short plat) or unit, and whether lots can be sold before the loan is repaid",
             "Term, extensions and their cost; prepayment penalty",
             "Personal guarantee or recourse; borrowing as an LLC",
             "Appraisal: as-is and after-repair values, who orders it, cost",
             "Days to close, and what they need from you (bank statements, track record, contractor bid, plans)"]


def borrower():
    path = os.path.join(HUB, "borrower.json")
    b = json.load(open(path)) if os.path.exists(path) else {}
    for k in ("fico", "completed_projects", "cash", "will_occupy", "first_time_buyer", "veteran", "llc"): b.setdefault(k, None)
    return b


def library():
    lib = json.load(open(LIB))
    for p in lib["products"]:
        if isinstance(p.get("loan_limit"), str): p["loan_limit"] = lib["limits"][p["loan_limit"]]
    return lib


def rate_of(p, L):
    if "rate" in p: return p["rate"]
    base = L.r30 if p["index"] == "MORTGAGE30US" else L.prime
    return base + p["spread"]


# ---------- one product against one deal ----------
def evaluate(p, need, L, b):
    """need: purpose, price, work, gross (finished value), arv_house (as-completed value of the house), months, work_months,
    close_days, partial_release (lots sold before payoff), owner_ok (strategy allows living there).
    Returns {fits, conditions, why_not, loan, rate, points_fees, interest, cash_in, financing_cost}"""
    why, cond = [], []
    purpose = need["purpose"]
    owner_path = purpose.startswith("owner_")
    if purpose not in p["purposes"]: why.append(f"not made for this ({purpose.replace('_', ' ')})")
    if owner_path and "owner" not in p["occupancy"]: why.append("investor product")
    if not owner_path and p["occupancy"] == ["owner"]: why.append("owner-occupants only")
    if owner_path:
        if b["will_occupy"] is False: why.append("needs you to live there 12 months")
        elif b["will_occupy"] is None: cond.append("only if you will live there for 12 months (using an owner-occupied loan for a flip is mortgage fraud)")
    if p.get("requires") == "veteran" and not b["veteran"]: (why if b["veteran"] is False else cond).append("eligible veterans only")
    fico_min = p.get("min_fico_investor", p["min_fico"]) if not owner_path else p["min_fico"]
    if fico_min:
        if b["fico"] is None: cond.append(f"credit score {fico_min}+")
        elif b["fico"] < fico_min: why.append(f"needs a {fico_min}+ credit score")
    deals = b["completed_projects"]
    if p.get("min_deals"):
        if deals is None: cond.append(f"{p['min_deals']}+ completed projects (yours or your builder's)")
        elif deals < p["min_deals"]: why.append(f"wants {p['min_deals']}+ completed projects; partner with a builder who has them")
    if p.get("entity_required") and b["llc"] is not True: cond.append("borrow through an LLC")
    if need["partial_release"] and not p["partial_release"]:
        cond.append("no lot releases: refinance (or pay it off) before the lots sell")
    term = p["term_months"] + p.get("extension_months", 0)
    if need["months"] > term: cond.append(f"project runs {need['months']} months, past its {term}-month term with extensions: refinance or extend")
    if need["close_days"] and p["close_days"] > need["close_days"]: cond.append(f"closes in about {p['close_days']} days: write the offer with a {p['close_days'] + 10}-day close")

    # ---- loan size ----
    P, W, G = need["price"], need["work"], need["gross"]
    R = need.get("reno", W)          # renovation lenders fund the house work only; plat and soft costs are cash
    deals_known = deals if deals is not None else 0
    if "max_ltv_owner" in p or "max_ltv_investor" in p:                      # agency / FHA / VA: one mortgage for price + renovation
        arv = need["arv_house"] or G
        basis = min(P + R, arv)
        if p.get("reno_cap_share") and R > p["reno_cap_share"] * basis: why.append(f"renovation {U.money(R)} is over {round(100 * p['reno_cap_share'])}% of the value")
        if p.get("reno_max") and R > p["reno_max"]: why.append(f"renovation {U.money(R)} is over the {U.money(p['reno_max'])} cap")
        if p.get("reno_min") and R < p["reno_min"]: why.append(f"renovation under {U.money(p['reno_min'])}")
        ltv = (p.get("max_ltv_owner_first_time") if b["first_time_buyer"] else None) or p.get("max_ltv_owner") if owner_path else p.get("max_ltv_investor")
        if not ltv: why.append("no investor version"); ltv = 0
        loan = ltv * basis
        if p.get("loan_limit") and loan > p["loan_limit"]:
            cond.append(f"loan capped at the {U.money(p['loan_limit'])} limit; the rest is your cash"); loan = p["loan_limit"]
        draw_part = min(loan, R)
    elif "max_ltv_land" in p:                                                 # land loan: lends on the land; the work is your cash
        loan = p["max_ltv_land"] * P; draw_part = 0
    elif "max_ltc" in p and "max_ltc_purchase" not in p:                     # construction or private money: share of all cost
        loan = p["max_ltc"] * (P * (1 + C["closing"]) + W)
        if p.get("max_ltarv"): loan = min(loan, p["max_ltarv"] * G)
        draw_part = min(loan, W)
    else:                                                                     # bridge: share of price + the work, capped on finished value
        ltarv = p["max_ltarv_new_investor"] if deals_known < p.get("new_investor_below_deals", 0) else p["max_ltarv"]
        loan = min(p["max_ltc_purchase"] * P + p["rehab_financed"] * R, ltarv * G); draw_part = min(loan, p["rehab_financed"] * R)
        if deals is None: cond.append(f"sized at {round(100 * ltarv)}% of finished value until you show 3 completed projects")
    loan = max(0, loan)

    # ---- cost over the project ----
    r = rate_of(p, L); m, wm = need["months"], need["work_months"]
    land_part = loan - draw_part
    interest = r / 12 * (land_part * m + draw_part * (wm * .55 + max(0, m - wm)))
    insurance = 0.0
    if p.get("pmi_over_80") and loan > .8 * (P + W): insurance += loan * p["pmi_over_80"] * m / 12
    if p.get("mip_annual"): insurance += loan * p["mip_annual"] * m / 12
    upfront = loan * (p.get("points", 0) + p.get("ufmip", 0) + p.get("funding_fee", 0)) + p.get("fees", 0)
    cost = interest + insurance + upfront
    cash_in = need["base_cost"] - loan + upfront
    return dict(key=p["key"], name=p["name"], lender_type=p["lender_type"], fits=not why, why_not=why, conditions=cond, loan=round(loan), rate=round(100 * r, 2),
                upfront=round(upfront), interest=round(interest + insurance), financing_cost=round(cost), cash_in=round(cash_in),
                net=round(need["net_before_financing"] - cost) if need.get("net_before_financing") is not None else None,
                fit_note=p["fits"], watch=p["watch"], sources=p.get("sources", []), verify=p.get("verify"))


def need_for(L, key, price, close_days, owner=False):
    fn = dict(U.STRATEGIES)[key]; r = fn(L, price, "base")
    if r is None: return None
    skip = ("Purchase", "Closing and title (1%)", "Property tax while held")
    work = sum(v for k, v in r["lines"].items() if k not in skip)
    reno = sum(v for k, v in r["lines"].items() if k.startswith("Renovation") or k.startswith("Backyard cottage"))
    purpose = PURPOSE[key]
    if owner: purpose = "owner_split" if purpose == "split" else "owner_rehab"
    wm = C["months"]["build"] if purpose.startswith("build") else C["rehab_months"]
    base_cost = r["cost"] - r["interest"]
    return dict(strategy=r["name"], purpose=purpose, price=price, work=work, reno=reno, gross=r["gross"], arv_house=L.value("renovated", "base") if key.startswith(("split", "build")) else r["gross"],   # what the lender appraises as completed
                months=r["months"], work_months=wm, close_days=close_days, partial_release=key.startswith("split") or key.startswith("build"),
                base_cost=base_cost, net_before_financing=(r["net"] + r["interest"]) if r["kind"] == "sell" else None,
                baseline=dict(loan=r["loan"], interest=r["interest"], net=r.get("net"), cash_in=r["cash_in"]))


def broker(pin):
    deal = json.load(open(os.path.join(HUB, "deals", f"{pin}.json")))
    uw = json.load(open(os.path.join(HUB, "underwrite", f"{pin}.json")))
    L = U.Lot(pin, uw["price"], uw.get("build")); lib = library(); b = borrower(); offer = deal["offer"]
    key = next(s["key"] for s in uw["strategies"] if s["cases"]["base"]["name"] == offer["strategy"])
    opts = {o["code"]: o for o in offer["options"]}
    out = dict(pin=pin, address=deal["address"], strategy=offer["strategy"], borrower=b, rates=L.rate_note, library_updated=lib["updated"], offers={}, owner_path=None, others=[])

    def run(need):
        res = [evaluate(p, need, L, b) for p in lib["products"]]
        res.sort(key=lambda x: (not x["fits"], x["financing_cost"]))
        return res

    # A: clean close at the top of its range
    a = opts["A"]; nA = need_for(L, key, a["max"], 30)
    out["offers"]["A"] = dict(price=a["max"], need={k: round(v) if isinstance(v, float) else v for k, v in nA.items() if k != "baseline"}, baseline=nA["baseline"], products=run(nA))
    # B: the seller carries the land; you fund the down payment and the work behind the seller's first deed of trust
    bo = opts["B"]; nB = need_for(L, key, bo["max"], 30)
    down = bo["max"] * 0.10; gap = down + bo["max"] * C["closing"] + nB["work"]
    out["offers"]["B"] = dict(price=bo["max"], gap=round(gap), down=round(down), work=round(nB["work"]),
                              products=[x for x in run(dict(nB, purpose="gap", price=0, work=gap, reno=gap, base_cost=gap, gross=nB["gross"])) if x["key"] == "private_money"],
                              note="Lenders want first position, and the seller's note holds it. Fund the down payment and the work with cash, a HELOC on property you own, or private money in second position, unless the seller agrees to subordinate to a lender.")
    # C: option now (fee + plat at your risk), close when the plat records
    co = opts["C"]; nC = need_for(L, key, co["max"], None)
    fn = dict(U.STRATEGIES)[key]
    early = sum(v for k, v in fn(L, co["max"], "base")["lines"].items() if "plat" in k.lower() or "design" in k.lower())   # spent during the option
    # after the plat records: buy, renovate, sell; the plat and design are already paid
    nC_close = dict(nC, months=C["rehab_months"] + C["months"]["sale"], work=nC["work"] - early, base_cost=nC["base_cost"] - early, net_before_financing=None)
    at_risk = round(co["ours"]["cash_in"])
    out["offers"]["C"] = dict(price=co["max"], at_risk_before_closing=at_risk, close_month=offer["entitlement_months"], products=run(nC_close),
                              note="Before closing you spend the option fee and the plat and design costs from cash or private money. At closing the lots are recorded, so a land loan with lot releases or a bridge loan funds the purchase and renovation for the remaining months.")
    # owner-occupant path: live in the house while the plat is in review
    if b["will_occupy"] is not False:
        nO = need_for(L, key, a["max"], 45, owner=True)
        owner_keys = {q["key"] for q in lib["products"] if "owner" in q["occupancy"] and q["key"] != "private_money"}
        if nO: out["owner_path"] = dict(price=a["max"], products=[x for x in run(nO) if x["key"] in owner_keys])
    # the other strategies the underwriting ran, best product for each
    for s in uw["strategies"]:
        if s["key"] == key: continue
        n = need_for(L, s["key"], a["max"], None)
        if not n: continue
        res = [x for x in run(n) if x["fits"]]
        if res: out["others"].append(dict(strategy=n["strategy"], best=res[0]["name"], loan=res[0]["loan"], rate=res[0]["rate"], cash_in=res[0]["cash_in"],
                                          financing_cost=res[0]["financing_cost"], conditions=res[0]["conditions"]))
    lp = os.path.join(HUB, "loans", f"{pin}_lenders.json")
    out["lenders"] = json.load(open(lp)) if os.path.exists(lp) else None
    out["questions"] = QUESTIONS
    out["gap_rate"] = round(100 * next(q for q in lib["products"] if q["key"] == "private_money")["rate"], 1)
    d = os.path.join(HUB, "loans"); os.makedirs(d, exist_ok=True)
    json.dump(out, open(os.path.join(d, f"{pin}.json"), "w"), indent=1, default=str)
    open(os.path.join(d, f"{pin}.md"), "w", encoding="utf-8").write(markdown(out))
    return out


def markdown(o):
    m = U.money; b = o["borrower"]
    known = {k: v for k, v in b.items() if v is not None}
    L = [f"# Loan options · {o['address']}", "", f"PIN {o['pin']} · plan: {o['strategy']} · rates: {o['rates']} · product library {o['library_updated']}", "",
         "## Your borrower profile", "",
         ("Known: " + ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in known.items()) + "." if known else "Not filled in yet.")
         + " Missing facts show up as conditions below; add them to data/hub/borrower.json to sharpen the answer.", ""]
    fit = lambda rs: [x for x in rs if x["fits"]]
    a = o["offers"]["A"]; best = fit(a["products"])
    L += ["## Offer A: clean close at " + m(a["price"]), ""]
    if best:
        cheap = best[0]; least = min(best, key=lambda x: x["cash_in"])
        if b["cash"]:
            ok = [x for x in best if x["cash_in"] <= b["cash"]]
            if ok: cheap = least = ok[0]
        for label, x in (("Lowest cost", cheap), ("Least cash", least)) if cheap is not least else (("Best fit", cheap),):
            L += [f"**{label}: {x['name']}** ({x['lender_type'].lower()}). Loan {m(x['loan'])} at {x['rate']}%, {m(x['upfront'])} in points and fees; "
                  f"your cash in {m(x['cash_in'])}; financing costs {m(x['financing_cost'])} over {a['need']['months']} months; net profit {m(x['net'])}."
                  + (f" Conditions: {'; '.join(x['conditions'])}." if x["conditions"] else ""), ""]
        gap = o["gap_rate"]
        L += [f"Short of cash for the lower-cost option? Private money in second position (about {gap}% plus a point) can fill the difference, if the first lender allows it.", ""]
    L += ["| Product | Works? | Loan | Rate | Points + fees | Your cash in | Financing cost | Net profit | Why not / conditions |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for x in a["products"]:
        L.append(f"| {x['name']} | {'yes' if x['fits'] and not x['conditions'] else 'if' if x['fits'] else 'no'} | {m(x['loan']) if x['fits'] else ''} | "
                 f"{str(x['rate']) + '%' if x['fits'] else ''} | {m(x['upfront']) if x['fits'] else ''} | {m(x['cash_in']) if x['fits'] else ''} | "
                 f"{m(x['financing_cost']) if x['fits'] else ''} | {m(x['net']) if x['fits'] and x['net'] is not None else ''} | {'; '.join(x['why_not'] or x['conditions'])} |")
    bl = a["baseline"]
    L += ["", f"The underwriting assumed a bridge loan of {m(bl['loan'])} costing {m(bl['interest'])} (net {m(bl['net'])}); the table re-prices each product on the same deal.", ""]
    bo = o["offers"]["B"]
    L += [f"## Offer B: seller financing at {m(bo['price'])}", "", bo["note"], "",
          f"You need {m(bo['gap'])} outside the seller's note: {m(bo['down'])} down, closing costs, and {m(bo['work'])} for the renovation and plat."]
    if bo["products"]:
        x = bo["products"][0]; L.append(f"Private money for all of it at about {x['rate']}% plus points would cost about {m(x['financing_cost'])} over the project.")
    co = o["offers"]["C"]; bc = fit(co["products"])
    L += ["", f"## Offer C: option, closing at plat recording ({m(co['price'])})", "", co["note"], "",
          f"Cash at risk before closing: {m(co['at_risk_before_closing'])} (option fee, plat and design)."]
    if bc:
        L.append(f"At closing (about month {co['close_month']}): " + "; ".join(f"**{x['name']}** {m(x['loan'])} at {x['rate']}%, cash in {m(x['cash_in'])}, cost {m(x['financing_cost'])}"
                                                                               + (f" ({'; '.join(x['conditions'])})" if x["conditions"] else "") for x in bc[:3]) + ".")
    if o.get("owner_path") and fit(o["owner_path"]["products"]):
        L += ["", "## If you live in the house while the plat is in review", "",
              "Owner-occupied renovation loans are the cheapest money here, but only if you truly move in for 12 months; the plat review takes about that long anyway. "
              "These loans do not release lots, so refinance into a land loan or bridge loan before the lots sell.", "",
              "| Product | Loan | Rate | Your cash in | Financing cost | Net profit | Conditions |", "| --- | --- | --- | --- | --- | --- | --- |"]
        L += [f"| {x['name']} | {m(x['loan'])} | {x['rate']}% | {m(x['cash_in'])} | {m(x['financing_cost'])} | {m(x['net']) if x['net'] is not None else ''} | {'; '.join(x['conditions'])} |"
              for x in fit(o["owner_path"]["products"])]
    if o["others"]:
        L += ["", "## Other strategies: best loan for each", "", "| Strategy | Best product | Loan | Rate | Your cash in | Conditions |", "| --- | --- | --- | --- | --- | --- |"]
        L += [f"| {x['strategy']} | {x['best']} | {m(x['loan'])} | {x['rate']}% | {m(x['cash_in'])} | {'; '.join(x['conditions'])} |" for x in o["others"]]
    if o.get("lenders"):
        L += ["", f"## Lenders to call (searched {o['lenders'].get('searched', '')})", "", "| Lender | Product | Published terms | Fits | Licence | Source |", "| --- | --- | --- | --- | --- | --- |"]
        L += [f"| {x['lender']} | {x['product']} | {x.get('terms', '')} | {x.get('fits', '')} | {x.get('license', 'check NMLS')} | [link]({x['url']}) |" for x in o["lenders"].get("lenders", [])]
        if o["lenders"].get("gaps"): L += ["", "Not found yet: " + o["lenders"]["gaps"]]
    L += ["", "## Ask every lender", ""] + [f"- {q}" for q in o["questions"]]
    L += ["", "Typical market terms from the product library (hub/loan_products.json), not quotes. Before applying, check each lender's licence on NMLS Consumer Access "
          "(nmlsconsumeraccess.org) or with the Washington DFI, and compare written term sheets."]
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("pin")
    print(markdown(broker(ap.parse_args().pin)))
