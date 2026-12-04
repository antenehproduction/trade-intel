"""SOP 4 deal structuring: the seller profile, your ceiling, and an offer menu of three structures with the seller's net for each.

  python -m hub.structure 2826049121                      (the best sale strategy from the underwriting)
  python -m hub.structure 2826049121 --strategy split_sell
Needs the lot's screen, comps and underwriting. Writes data/hub/deals/<pin>.json (the deal record) and <pin>.md (the offer memo).

The menu (SOP 4):
  A  clean price, fast close, hard-money financed                        - priced from the opening offer up to the ceiling
  B  higher price, seller carries a note (10% down, interest-only)       - priced so your profit equals A at the same step
  C  higher price paid when the plat records (option, seller keeps it)   - priced so your profit equals A at the same step
B and C cost you less to carry, so you can pay more and still earn what A earns; the seller trades speed for price.
Public records only: no owner or taxpayer names or mailing addresses are read. Never use a seller's distress as pressure (RCW 61.34).
"""
import argparse, json, os, time
import pandas as pd

from .config import BUILD_EXCEPTION as X, COSTS as C, CRITERIA as K, DATA, GRADING as G, HUB, OFFER as O
from . import underwrite as U
from .comps import market_value

INSTRUMENT = {"2": "warranty deed", "3": "statutory warranty deed", "4": "special warranty deed", "15": "quit claim deed", "19": "executor's deed",
              "18": "trustee's deed", "24": "personal representative's deed", "10": "real estate contract", "22": "bargain and sale deed", "27": "deed"}
REASON = {"1": "", "8": "estate settlement", "6": "executor transfer", "19": "gift / family transfer", "11": "divorce settlement", "10": "property settlement",
          "4": "foreclosure", "5": "trust", "7": "testamentary trust", "18": "other"}


# ---------- seller profile (public records only) ----------
def history(pin):
    """every recorded transfer of the parcel: date, price, deed type, reason. Cached; no names are read."""
    path = os.path.join(HUB, "cache", "history", f"{pin}.json")
    if os.path.exists(path): return json.load(open(path))
    rows = []
    for ch in pd.read_csv(os.path.join(DATA, "kc_assessor", "csv", "EXTR_RPSale.csv"), dtype=str, encoding="latin-1", chunksize=500_000,
                          usecols=["Major", "Minor", "DocumentDate", "SalePrice", "SaleInstrument", "SaleReason"]):
        rows.append(ch[(ch.Major.str.strip() == pin[:6]) & (ch.Minor.str.strip() == pin[6:])])
    H = pd.concat(rows)
    H["d"] = pd.to_datetime(H.DocumentDate, format="%m/%d/%Y", errors="coerce")
    out = [dict(date=r.d.strftime("%Y-%m-%d"), price=int(float(r.SalePrice or 0)), deed=INSTRUMENT.get(str(r.SaleInstrument).strip(), "deed"),
                reason=REASON.get(str(r.SaleReason).strip(), "other")) for r in H.sort_values("d").itertuples() if not pd.isna(r.d)]
    os.makedirs(os.path.dirname(path), exist_ok=True); json.dump(out, open(path, "w"))
    return out


def profile(pin, sc, hist):
    f = sc["facts"]; today = pd.Timestamp("today")
    market = [h for h in hist if h["price"] >= 50_000 and not h["reason"]]
    last = hist[-1] if hist else None; last_mkt = market[-1] if market else None
    years = round((today - pd.Timestamp(last["date"])).days / 365.25, 1) if last else None
    signs = []
    if years and years >= K["owner_years_min"]: signs.append(f"held {years:.0f} years since the last recorded transfer")
    if last and last["reason"] in ("estate settlement", "executor transfer") or (last and "personal representative" in last["deed"]):
        signs.append("last transfer was an estate transfer: heirs often prefer a simple sale")
    if last and last["reason"] == "gift / family transfer": signs.append("last transfer was within a family")
    if (f.get("condition") or 3) <= 2: signs.append("the Assessor rates the house in fair or poor condition")
    if f.get("oil_heat"): signs.append("oil heat: a tank decommission is part of any sale")
    if f.get("year_built") and f["year_built"] < 1960 and (f.get("condition") or 3) <= 3: signs.append(f"{today.year - f['year_built']}-year-old house, average condition: deferred updates likely")
    mkt_years = (today - pd.Timestamp(last_mkt["date"])).days / 365.25 if last_mkt else None    # a loan amortizes from the purchase, not the last transfer
    tell = "only the title report or the Recorder's deeds of trust will tell (a refinance does not show in sale records)"
    loan = ("Unknown; read the title report" if not last_mkt else
            f"Bought for ${last_mkt['price']:,} in {last_mkt['date'][:7]}: a purchase loan from then likely still carries most of its balance; {tell}"
            if mkt_years < 15 else
            f"No market sale shows in these records after {last_mkt['date'][:4]}; a loan from then, if any, is likely small after {mkt_years:.0f} years, but {tell}")
    return dict(years_owned=years, last_transfer=last, last_market_sale=last_mkt, transfers=hist, likely_loan=loan, signs=signs)


# ---------- the offer menu ----------
def seller_net(price, fee=0.0):
    """what the seller keeps from the price after excise tax and their closing costs (direct sale, no commission), before any loan payoff"""
    return price - U.reet(price) - price * O["seller_closing"] - fee


def menu(L, key):
    fn = dict(U.STRATEGIES)[key]; rc = L.cons_rate("base"); pts = C["points"]
    r0 = fn(L, L.price, "base")
    ent = C["months"]["design"] + L.city_c["permit_months"]           # months until the plat (or permit) is in hand
    net = lambda P: fn(L, P, "base")["net"]
    land_draw = lambda P: min(fn(L, P, "base")["loan"], K["construction_ltc"] * P * (1 + C["closing"]))

    def b_net(P):   # seller note on the land instead of the hard-money land draw: lower rate, no points on that part
        r = fn(L, P, "base"); note = P * (1 - O["note_down"])
        return r["net"] + land_draw(P) * (rc * r["months"] / 12 + pts) - note * O["note_rate"] * r["months"] / 12

    def c_net(P):   # option: close when the plat records; no land interest or tax while it is in review, but no rent either.
        r = fn(L, P, "base")    # the renovation and the sale still follow the closing, so the carry saved is the months before them
        saved = max(0, r["months"] - C["rehab_months"] - C["months"]["sale"])
        return r["net"] + land_draw(P) * rc * saved / 12 + P * C["tax"] * saved / 12 - r.get("interim_rent", 0)

    def b_cost(P):  # B's all-in cost: the seller's note in place of the hard-money land draw and its points
        r = fn(L, P, "base")
        return r["cost"] - land_draw(P) * (rc * r["months"] / 12 + pts) + P * (1 - O["note_down"]) * O["note_rate"] * r["months"] / 12

    def c_cost(P):  # C's all-in cost: no land interest or tax before closing
        r = fn(L, P, "base"); saved = max(0, r["months"] - C["rehab_months"] - C["months"]["sale"])
        return r["cost"] - land_draw(P) * rc * saved / 12 - P * C["tax"] * saved / 12

    mx = U.max_prices(L, fn, "base"); ceiling, opening = mx["ceiling"], mx["rule_65"]
    ex = U.build_exception(L, fn) if key.startswith("build") and r0["kind"] == "sell" else None
    if ex and ex["ceiling"] and ex["ceiling"] > (ceiling or 0):      # the new-build exception pays more than the 70% rule allows
        ceiling, opening = ex["ceiling"], round(ex["ceiling"] * X["open_pct"], -3)
    else: ex = None
    if not ceiling: return None
    steps = {"open": opening or ceiling, "max": ceiling}
    def match(f, target):   # the price at which structure f earns what A earns at its own price
        return U.solve(lambda P: f(P) - target, lo=0, hi=3 * ceiling)
    out = dict(strategy=r0["name"], plan=r0["plan"], ceiling=ceiling, opening=steps["open"], months=r0["months"], entitlement_months=ent,
               rule_70=mx["rule_70"], rule_65=mx["rule_65"], profit_bar=mx.get("profit_bar"), net_250k=mx.get("net_250k"), likely=L.likely, exception=ex, options=[])
    A = {k: v for k, v in steps.items()}
    B = {k: match(b_net, net(v)) for k, v in steps.items()}
    Cp = {k: match(c_net, net(v)) for k, v in steps.items()}
    for code, prices, terms in (
        ("A", A, f"Cash or hard-money close in {O['clean_close_days']} days; {O['feasibility_days']}-day feasibility; as-is; buyer pays escrow"),
        ("B", B, f"{round(100 * O['note_down'])}% down; seller carries the rest at {round(100 * O['note_rate'], 1)}% interest-only, "
                 f"paid at each sale with lots released at {round(100 * O['note_release'])}% of their share; balloon at month {r0['months'] + 6}"),
        ("C", Cp, f"Option to buy: {round(100 * O['option_fee'])}% option fee now (applied to the price); buyer files and pays for the plat; "
                  f"close within 30 days of plat recording, about month {ent}; {O['option_extensions']} paid extensions; memorandum recorded")):
        mxp = prices["max"]; r = fn(L, mxp, "base")
        if code == "A":
            ours = dict(net=r["net"], roc=r["roc"], cash_in=r["cash_in"])
            own = dict(financing=f"Hard-money or construction loan, {round(100 * K['construction_ltc'])}% of cost", cost=r["cost"], net=r["net"])
            s_close = seller_net(mxp); s_total = s_close; when = f"{O['clean_close_days']} days"
        elif code == "B":
            note = mxp * (1 - O["note_down"]); interest = note * O["note_rate"] * r["months"] / 12
            # the seller's deed of trust holds first position, so a hard-money lender will not fund behind it: the work is your cash or private money
            work = r["cost"] - r["interest"] - mxp * (1 + C["closing"])
            ours = dict(net=round(b_net(mxp)), roc=round(100 * b_net(mxp) / b_cost(mxp), 1), cash_in=round(mxp * (O["note_down"] + C["closing"]) + work))
            own = dict(financing=f"{round(100 * O['note_down'])}% down; the seller carries the land at {round(100 * O['note_rate'], 1)}% interest-only; "
                                 "the work on your cash or private money", cost=b_cost(mxp), net=b_net(mxp))
            s_close = mxp * O["note_down"] - U.reet(mxp) - mxp * O["seller_closing"]; s_total = seller_net(mxp) + interest
            when = f"{round(100 * O['note_down'])}% at closing, the rest as lots and the house sell (by month {r['months'] + 6}), plus {U.money(interest)} interest"
        else:
            fee = mxp * O["option_fee"]
            at_risk = sum(v for k, v in r["lines"].items() if "plat" in k.lower() or "design" in k.lower())   # spent before you own it
            ours = dict(net=round(c_net(mxp)), roc=round(100 * c_net(mxp) / c_cost(mxp), 1), cash_in=round(fee + at_risk))
            own = dict(financing=f"Option: no land interest or tax until closing at about month {ent}; hard-money loan from closing; no rent before closing",
                       cost=c_cost(mxp), net=c_net(mxp))
            s_close = seller_net(mxp); s_total = s_close
            when = f"{U.money(fee)} option fee now, the balance at about month {ent}; keeps the house and its rent until then"
        own.update(cost=round(own["cost"]), net=round(own["net"]), roc=round(100 * own["net"] / own["cost"], 1),
                   share=round(100 * own["cost"] / r["gross"], 1), months=r["months"])
        out["options"].append(dict(code=code, terms=terms, open=round(prices["open"] or 0, -3), max=round(mxp, -3), ours=ours, own=own,
                                   seller_at_close=round(s_close), seller_total=round(s_total), seller_when=when))
    return out


STACKS = [
    ("Owner-occupied loan (FHA or conventional)", "House hack; you live there 12 months", "Occupancy rules; one at a time"),
    ("Hard money / construction loan, 90% of cost", "Rehab, split or build", "Interest and points; draw schedule"),
    (f"DSCR hold loan, {round(100 * K['hold_ltv'])}% of value", "Keeping a rental after the work", f"Rent must pass the {K['hold_dscr']:.2f} cover"),
    ("Seller financing (note + deed of trust)", "Long-held, mortgage-free owner", "Partial release per lot; subordination to a construction lender"),
    ("Real estate contract (seller keeps title until paid)", "Seller wants income and security", "Forfeiture rules under RCW 61.30"),
    ("Option to purchase", "Tie up land while you plat or permit", "Option fee, term, extensions; record a memorandum"),
    ("Subject-to existing loan", "Seller has a low-rate loan", "Lender's due-on-sale right"),
    ("Joint venture / private money", "Short of cash for the equity", "Written split, control and exit"),
]


def structure(pin, key=None):
    uw = json.load(open(os.path.join(HUB, "underwrite", f"{pin}.json")))
    sc = json.load(open(os.path.join(HUB, "screens", f"{pin}.json")))
    L = U.Lot(pin, uw["price"], uw.get("build"))
    sells = [s for s in uw["strategies"] if s["cases"]["base"]["kind"] == "sell" and (s["max"]["base"].get("ceiling") or (s.get("exception") or {}).get("ceiling"))]
    if key is None:
        if not sells: raise SystemExit("No sale strategy meets the bars at any price: walk, or re-run the comps and underwriting")
        # the plan that can pay the most and still meet the bars (its ceiling, or the new-build exception's); ties go to the bigger profit
        top = lambda s: max(s["max"]["base"].get("ceiling") or 0, (s.get("exception") or {}).get("ceiling") or 0)
        key = max(sells, key=lambda s: (top(s), s["cases"]["base"]["net"]))["key"]
    hist = history(pin); offer = menu(L, key)
    if offer: offer["market"], offer["values"] = market_value(pin)
    # the underwriting page shows the offers, each with its own financing, so the page and the offer agree
    uw["offers"] = dict(strategy=offer["strategy"], exception=bool(offer.get("exception")),
                        options=[dict(code=x["code"], price=x["max"], **x["own"]) for x in offer["options"]]) if offer else None
    json.dump(uw, open(os.path.join(HUB, "underwrite", f"{pin}.json"), "w"), indent=1, default=str)
    open(os.path.join(HUB, "underwrite", f"{pin}.md"), "w", encoding="utf-8").write(U.markdown(uw))
    deal = dict(pin=pin, address=uw["address"], city=uw["city"], zone=uw["zone"], stage="offer drafted", updated=time.strftime("%Y-%m-%d"),
                screen_call=sc["call"], profile=profile(pin, sc, hist), offer=offer, stacks=STACKS,
                contingencies=["Feasibility (survey, plat pre-application, arborist, geotech, sewer and utility availability)",
                               "Title: commitment reviewed, liens and deeds of trust identified for payoff", "Inspection (house, side sewer scope, oil tank sweep)",
                               "Financing (A and B)", "Plat or permit approval (structure C, and B when the note depends on lot sales)"],
                law=["RCW 61.34: distressed-property conveyances; if the owner is in foreclosure, stop and get counsel",
                     "RCW 61.30: real estate contract forfeiture rules (structure B as a contract)", "RCW 64.06: seller disclosure statement (Form 17)",
                     "Washington excise tax affidavit at closing; the seller pays the excise tax shown in the seller nets",
                     "Record a memorandum of option (structure C) so the option survives a sale or lien"])
    d = os.path.join(HUB, "deals"); os.makedirs(d, exist_ok=True)
    json.dump(deal, open(os.path.join(d, f"{pin}.json"), "w"), indent=1, default=str)
    open(os.path.join(d, f"{pin}.md"), "w", encoding="utf-8").write(markdown(deal))
    return deal


def markdown(dl):
    m = U.money; p, o = dl["profile"], dl["offer"]
    mv = o.get("market") or o["likely"]; best = max(o["options"], key=lambda x: x["max"])
    vals = ", ".join(f"{k} {m(v)}" for k, v in (o.get("values") or {}).items())
    L = [f"# Offer memo · {dl['address']}, {dl['city']}", "", f"PIN {dl['pin']} · zone {dl['zone']} · stage: {dl['stage']} ({dl['updated']}) · screen call: {dl['screen_call']}", "",
         "## The seller (public records only)", ""]
    if p["last_transfer"]:
        t = p["last_transfer"]
        L.append(f"- Last recorded transfer {t['date']}: {m(t['price']) if t['price'] else 'no price'}, {t['deed']}{', ' + t['reason'] if t['reason'] else ''}; "
                 f"{p['years_owned']:.0f} years ago. {len(p['transfers'])} transfer{'s' if len(p['transfers']) != 1 else ''} on record.")
    L += [f"- Loan: {p['likely_loan']}."] + [f"- {s[0].upper() + s[1:]}." for s in p["signs"]]
    L += ["- Talk about what the owner wants (timing, a place to go, income, less hassle); never press on hardship. If the property is in foreclosure, stop: RCW 61.34 applies.", ""]
    L += [x for x in ["## Your ceiling", "", f"Plan: **{o['strategy']}**. {o['plan']}.", "",
          f"- 70% rule: {m(o['rule_70'])}; 65% rule: {m(o['rule_65'])}; 20% on cost: {m(o['profit_bar'])}; "
          + (f"the $250k net target holds up to {m(o['net_250k'])}" if o.get("net_250k") else "net stays under the $250k target at any price (allowed: the target is not a bar)"),
          (f"- **New-build exception (SOP 3):** {'the 70% rule allows only ' + m(o['rule_70']) if o['rule_70'] else 'no price passes the 70% rule'}, "
           "but this lot passes all three exception tests: a strong location, the higher "
           f"margin and less development risk ({'; '.join(o['exception']['why'])}). The ceiling is the highest price that keeps all three. "
           "It needs your sign-off (bucket Close) before an offer." if o.get("exception") else None),
          f"- **Ceiling {m(o['ceiling'])}** ({'the new-build exception' if o.get('exception') else 'the lower of the 70% rule and 20% on cost'}). Open at {m(o['opening'])}. "
          + (f"Market value {m(mv)}: the middle of {vals}." if vals else f"Likely market price {m(mv)}."),
          "- " + (f"The best offer ({best['code']} at {m(best['max'])}) is {int(100 * best['max'] / mv)}% of market value: an offer that far under market rarely lands. "
                  "Put it on Watch with a follow-up date rather than offering."
                  if mv and best["max"] < G["offer_lands"] * mv else
                  f"The clean offer is {int(100 * o['ceiling'] / mv)}% of market value, below what the owner could get on the market, so lead with "
                  f"{best['code']} ({int(100 * best['max'] / mv)}%)."
                  if mv and mv > o["ceiling"] else "The ceiling is at or above market value: a clean offer can compete."), "",
          "## Offer menu", "", "Each structure is priced so you earn the same as the clean offer at the same step; the seller picks speed or price.", "",
          "| Option | Open | Up to | Terms | Seller nets at closing | Seller receives in total | When | Your net at the top | Your cash in |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"] if x is not None]
    for x in o["options"]:
        L.append(f"| **{x['code']}** | {m(x['open'])} | **{m(x['max'])}** | {x['terms']} | {m(x['seller_at_close'])} | {m(x['seller_total'])} | {x['seller_when']} | "
                 f"{m(x['ours']['net'])} ({x['ours']['roc']}%) | {m(x['ours']['cash_in'])} |")
    L += ["", "Seller figures are after Washington excise tax and their escrow and title costs, with no commission (direct sale), before paying off any loan. "
          "B's total adds the note interest; the seller should ask their CPA about installment-sale treatment. C's seller also keeps the rent until closing.", "",
          "Your cash: in B the seller's deed of trust is first, so fund the renovation and plat with cash or private money (a hard-money lender will not sit behind it) "
          "unless the seller subordinates. In C your cash in is the option fee plus the plat and design costs you spend before you own the lot: money at risk if the plat fails.", "",
          "## Capital stack", "", "| Structure | Use it when | Watch for |", "| --- | --- | --- |"]
    L += [f"| {a} | {b} | {c} |" for a, b, c in dl["stacks"]]
    L += ["", "## Next steps", "", "1. Call or write the owner; offer the menu, not a single number.", "2. Letter of intent on the structure they pick.",
          "3. Purchase and sale agreement with these contingencies:"] + [f"   - {c}" for c in dl["contingencies"] if c]
    L += ["4. Record the decision and terms in this deal record (data/hub/deals).", "", "Rules to respect:", ""] + [f"- {x}" for x in dl["law"]]
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("pin"); ap.add_argument("--strategy")
    a = ap.parse_args()
    print(markdown(structure(a.pin, a.strategy)))
