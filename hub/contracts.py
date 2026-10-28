"""SOP 5 contracts library: for each offer in the deal record, the documents to prepare, a term sheet for the attorney, the contingency
calendar, the due-diligence and closing checklists, and a letter of intent to send.

  python -m hub.contracts 2826049121                              (opening prices, mutual acceptance a week from today)
  python -m hub.contracts 2826049121 --step max --accept 2026-11-09
Needs the lot's screen, underwriting and deal record (hub.structure); uses the loan memo (hub.loans) when there is one.
Writes data/hub/contracts/<pin>.json, <pin>.md (the offer package) and <pin>_loi.md (the letter of intent).

The documents, clause bank, checklists and Washington rules (with their sources) live in hub/contract_library.json.
This is term language for a Washington real estate attorney to draft from, not contract text or legal advice.
No names are filled in anywhere: the letter is addressed to the owner, and you add your own details.
"""
import argparse, datetime as dt, json, os

from .config import COSTS as C, HUB, OFFER as O
from . import underwrite as U
from .structure import seller_net

HERE = os.path.dirname(os.path.abspath(__file__))
m = U.money
NAMES = {"A": "clean close", "B": "seller financing", "C": "option to buy"}


class Blank(dict):          # a field the deal does not supply prints as [field], for you to fill in
    def __missing__(self, k): return f"[{k}]"


def bdays(d, n):            # n business days after d; weekends skipped, holidays not (escrow confirms)
    while n:
        d += dt.timedelta(1); n -= d.weekday() < 5
    return d


def add_months(d, n):
    y, mo = divmod(d.month - 1 + n, 12)
    return dt.date(d.year + y, mo + 1, min(d.day, 28))


def day(d): return d if isinstance(d, str) else f"{d:%b} {d.day}, {d.year}"


def street(a):              # "2201 NE 120TH ST" -> "2201 NE 120th St"
    return " ".join(w if w in ("N", "S", "E", "W", "NE", "NW", "SE", "SW") else w.lower() if w[0].isdigit() else w.capitalize() for w in a.split())


def conditions(sc, key):
    f, lay, sl = sc["facts"], sc["layers"], sc.get("slope") or {}
    yb = f.get("year_built") or 0
    hazard = any(v.get("hit") for k, v in lay.items() if v.get("group") == "critical" and any(w in k for w in ("steep", "slide", "erosion")))
    trees = any(c["check"] == "Large trees" and c["status"] == "flag" for c in sc["checks"])
    return dict(split=key.startswith("split"), build=key.startswith("build"), house=bool(f.get("house_sf")), pre1978=0 < yb < 1978,
                oil=bool(f.get("oil_heat")) or 0 < yb < 1970, trees=trees, slope=hazard or (sl.get("grade_pct") or 0) >= 15,
                slope_spot=(sl.get("steepest_pct") or 0) >= 15, private=True)


def applies(e, code, cond):
    w = e.get("when")
    return code in e.get("offers", []) and (not w or cond.get(w) or (w == "slope" and cond["slope_spot"]))


def releases(note, base, pct):
    """the note split over the parcels by expected sale value; each lot is released at pct of its share, the last parcel pays the rest"""
    lot, house, gross = base.get("lot_value"), base.get("house_value"), base["gross"]
    if not lot: return []
    n = round((gross - (house or 0)) / lot)
    parcels = [(f"Lot {i + 2} (vacant)", lot) for i in range(n)] + ([("Lot 1 (the house)", house)] if house else [])
    out, bal = [], note
    for i, (name, v) in enumerate(parcels):
        share = note * v / gross
        pay = bal if i == len(parcels) - 1 else min(bal, pct * share)
        bal -= pay
        out.append(dict(parcel=name, sale=round(v), share=round(share), release=round(pay), balance=round(bal)))
    return out


def loan_fit(loans, code, close_days):
    """what the loan memo says about closing on time with each product that fits this offer"""
    if not loans or not loans["offers"].get(code, {}).get("products"): return ""
    days = {p["key"]: p["close_days"] for p in json.load(open(os.path.join(HERE, "loan_products.json")))["products"]}
    bits = []
    for p in loans["offers"][code]["products"]:
        if not p["fits"] or p["key"] == "private_money": continue
        d = days.get(p["key"], 0)
        bits.append(f"the {p['name'][0].lower() + p['name'][1:]} closes in about {d} days"
                    + (", so it fits" if d <= close_days else f", so write a {d + 10}-day close if you use it"))
    return ("From the loan memo: " + "; ".join(bits) + ".") if bits else ""


def package(pin, step="open", accept=None):
    rd = lambda *p: json.load(open(os.path.join(HUB, *p)))
    dl, sc, uw = rd("deals", f"{pin}.json"), rd("screens", f"{pin}.json"), rd("underwrite", f"{pin}.json")
    loans = rd("loans", f"{pin}.json") if os.path.exists(os.path.join(HUB, "loans", f"{pin}.json")) else None
    lib = json.load(open(os.path.join(HERE, "contract_library.json"), encoding="utf-8"))
    o = dl["offer"]; uws = next(s for s in uw["strategies"] if s["cases"]["base"]["name"] == o["strategy"]); base_case = uws["cases"]["base"]
    cond = conditions(sc, uws["key"])
    D = dt.date.fromisoformat(accept) if accept else dt.date.today() + dt.timedelta(7)
    feas = D + dt.timedelta(O["feasibility_days"]); title = D + dt.timedelta(5 + O["title_object_days"])
    f17 = bdays(D, 5); f17_ok = bdays(f17, 3); lead = D + dt.timedelta(10)
    city = dl["city"]
    coach = {"Seattle": "Seattle SDCI coaching session", "Shoreline": "Shoreline pre-application meeting"}.get(city, "city pre-application meeting")
    checks = [("zoning and lot count at a " + coach, True), ("boundary survey and preliminary short plat layout", cond["split"]),
              ("arborist report", cond["trees"]), ("geotechnical report", cond["slope"]), ("utility availability and side sewer", True),
              ("street improvements the plat will require", cond["split"]), ("permit history", True), ("the updated pro forma", True)]
    b_need = next(x for x in o["options"] if x["code"] == "B")["ours"]["cash_in"]; cash = ((loans or {}).get("borrower") or {}).get("cash")
    cond["private"] = not (cash and cash >= b_need)           # B: the down payment and work come from outside the seller's note
    v0 = dict(address=street(dl["address"]), city=city, zip=sc["zip"], pin_fmt=f"{pin[:6]}-{pin[6:]}", escrow="[escrow company]", plat="short plat", coaching=coach,
              feas_days=O["feasibility_days"], feas_date=day(feas), title_days=O["title_object_days"], earnest_pct=round(100 * O["earnest_pct"]),
              ceiling=m(o["ceiling"]), feas_list=", ".join(t for t, ok in checks if ok),
              oil_sweep=", oil tank sweep" if cond["oil"] else "", lead_test=", lead-paint test (10 days, Form 22J)" if cond["pre1978"] else "")
    months = o["months"]; ent = o["entitlement_months"]
    offers, rel = {}, []
    for x in o["options"]:
        code, P = x["code"], x[step]; v = dict(v0, price=m(P), earnest=m(round(P * O["earnest_pct"], -2)))
        cal = [("Mutual acceptance (C: option signed)", D), ("Earnest money (C: option fee) into escrow", bdays(D, 2))]
        if code == "A":
            close = D + dt.timedelta(O["clean_close_days"])
            v.update(price_terms=f"{m(P)}, paid in full at closing (your cash plus a loan)", close_days=O["clean_close_days"], close_date=day(close),
                     loan_fit=loan_fit(loans, "A", O["clean_close_days"]))
            seller = dict(at_signing=0, at_close=seller_net(P), total=seller_net(P))
            cal.append(("Evidence of funds", bdays(D, 3)))
        elif code == "B":
            close = D + dt.timedelta(O["note_close_days"]); down = P * O["note_down"]; note = P - down
            interest = note * O["note_rate"] * months / 12; bal_date = add_months(close, months + 6)
            work = x["ours"]["cash_in"] - x["max"] * (O["note_down"] + C["closing"])      # plat, renovation and tax, from the offer memo
            v.update(price_terms=f"{m(P)}: {m(down)} down at closing and a seller's note for {m(note)}", close_days=O["note_close_days"],
                     close_date=day(close), down=m(down), down_pct=round(100 * O["note_down"]), note=m(note), rate=round(100 * O["note_rate"], 1),
                     monthly=m(note * O["note_rate"] / 12), balloon=months + 6, balloon_date=day(bal_date),
                     release_pct=round(100 * O["note_release"]), gap=m(round(P * (O["note_down"] + C["closing"]) + work, -3)))
            seller = dict(at_signing=0, at_close=down - U.reet(P) - P * O["seller_closing"], total=seller_net(P) + interest, interest=interest)
            rel = releases(note, base_case, O["note_release"]) if cond["split"] else []
        else:
            close = None; fee = P * O["option_fee"]; term = add_months(D, ent)
            outside = term + dt.timedelta(O["option_extensions"] * O["option_extension_days"])
            v.update(price_terms=f"{m(P)}, paid at closing less the option and extension fees", fee=m(fee), fee_pct=round(100 * O["option_fee"]),
                     term_months=ent, term_date=day(term), ext_n=O["option_extensions"], ext_days=O["option_extension_days"],
                     ext_fee=m(O["option_extension_fee"]), outside_date=day(outside), exercise_days=O["option_close_days"])
            seller = dict(at_signing=fee, at_close=seller_net(P) - fee, total=seller_net(P))
            cal.append(("Memorandum of option recorded", bdays(D, 5)))
        cal += [("Form 17 due from the seller", f17), ("Approve or rescind Form 17", f17_ok), ("Title objections due", title)]
        if cond["pre1978"]: cal.append(("Lead-paint testing ends", lead))
        cal.append(("Feasibility ends: waive or walk (C: option fee goes to the seller)", feas))
        if code == "C":
            cal += [("Short plat records (target)", add_months(D, ent)), ("Option term ends", term), ("Last extension ends", outside),
                    ("Closing", f"{O['option_close_days']} days after the plat records")]
        else:
            cal.append(("Closing", close))
        if code == "B": cal.append(("Seller's note paid off (balloon)", bal_date))
        clauses = []
        for c in lib["clauses"]:
            if not applies(c, code, cond): continue
            refs = ([f"NWMLS Form {c['form']}"] if c.get("form") else []) + [next(l["cite"] for l in lib["law"] if l["key"] == k) for k in c.get("law", [])]
            clauses.append(dict(key=c["key"], title=c["title"], text=c["text"].format_map(Blank(v)), refs=refs))
        offers[code] = dict(price=P, open=x["open"], max=x["max"], close=close, seller={k: round(s) for k, s in seller.items()},
                            clauses=clauses, calendar=cal, vars=v)
    due = {"title": title, "feas": feas, "lead": lead, "form17": f17_ok, "hard": feas, "app": "with the plat application", "close": "before closing"}
    chk = {c["check"]: c["detail"] for c in sc["checks"]}; f = sc["facts"]; r = sc.get("rules") or {}; lt = dl["profile"].get("last_transfer")
    water = sc["layers"].get("sea_water", {}).get("nearest_ft")
    known = dict(title=f"Last transfer {lt['date']} ({lt['deed']}); any loan shows only in the title report" if lt else "",
                 zoning=f"{r.get('zone')}: {r.get('homes')} homes allowed; {r.get('split_lots')} lots by short plat" if r else "",
                 trees=chk.get("Large trees", ""), geotech=chk.get("Steep slope or landslide", "") + (f"; steepest spot {sc['slope']['steepest_pct']}%" if cond["slope_spot"] else ""),
                 utilities=chk.get("Sewer available", "") + (f"; water main {water} ft away" if water else ""),
                 oil=f"House built {f.get('year_built')}; " + ("oil heat on record" if f.get("oil_heat") else "no oil heat on record (a tank can still be buried)"),
                 hazmat=f"House built {f.get('year_built')}", critical="; ".join(chk.get(k, "") for k in ("Flood zone", "Wetland or stream") if chk.get(k)),
                 street="Fronts " + " and ".join(sc["site"].get("frontage") or []) + (" (corner lot)" if sc["site"].get("corner") else ""),
                 occupants="Not known: ask", lender="See the loan memo (data/hub/loans)" if loans else "Run hub.loans", proforma=f"Ceiling {m(o['ceiling'])}")
    dd = []
    for d in lib["due_diligence"]:
        if d.get("when") and not (cond.get(d["when"]) or (d["when"] == "slope" and cond["slope_spot"])): continue
        item = d["item"].format_map(Blank(v0)) + (" (only if you build on the steeper spot)" if d["key"] == "geotech" and not cond["slope"] else "")
        ab = dict(offers["A"]["calendar"]).get("Evidence of funds", feas) if d["ab"] == "funds" else due[d["ab"]]
        dd.append(dict(key=d["key"], item=item, who=d["who"].format_map(Blank(v0)), due_ab=ab, due_c=due[d["c"]], known=known.get(d["key"], "")))
    docs = [dict(name=d["name"], use=d["use"], terms=d["terms"], source=d["source"].replace("<pin>", pin), optional=d.get("optional", False),
                 offers=[c for c in "ABC" if applies(d, c, cond)]) for d in lib["documents"]]
    pk = dict(pin=pin, address=v0["address"], city=city, strategy=o["strategy"], plan=o["plan"], ceiling=o["ceiling"], opening=o["opening"],
              step=step, accept=D, made=dt.date.today(), conditions=cond, offers=offers, releases=rel, documents=docs, due_diligence=dd,
              closing=lib["closing"], questions=[dict(q=q["q"].format_map(Blank(v0)), offers=q["offers"]) for q in lib["questions"]],
              law=lib["law"], library_updated=lib["updated"])
    out = os.path.join(HUB, "contracts"); os.makedirs(out, exist_ok=True)
    json.dump(pk, open(os.path.join(out, f"{pin}.json"), "w"), indent=1, default=str)
    open(os.path.join(out, f"{pin}.md"), "w", encoding="utf-8").write(markdown(pk))
    open(os.path.join(out, f"{pin}_loi.md"), "w", encoding="utf-8").write(loi(pk))
    return pk


def markdown(pk):
    of = pk["offers"]
    L = [f"# Offer package · {pk['address']}, {pk['city']}", "",
         f"PIN {pk['pin']} · plan: {pk['strategy']} ({pk['plan']}) · ceiling {m(pk['ceiling'])}, open at {m(pk['opening'])} · "
         f"prices at the **{pk['step']}** step · mutual acceptance assumed {day(pk['accept'])} · made {pk['made']}", "",
         "> Term language for a Washington real estate attorney to draft from, not contract text or legal advice. Nothing is signed until the attorney "
         "has reviewed it, and no contingency is waived until its checklist line below is done (SOP 5).", "",
         "## The menu", "", "| | A · clean close | B · seller financing | C · option to buy |", "| --- | --- | --- | --- |",
         "| Price | " + " | ".join(m(of[c]["price"]) for c in "ABC") + " |",
         "| Seller receives at signing | " + " | ".join(m(of[c]["seller"]["at_signing"]) if of[c]["seller"]["at_signing"] else "—" for c in "ABC") + " |",
         "| Seller keeps at closing | " + " | ".join(m(of[c]["seller"]["at_close"]) for c in "ABC") + " |",
         "| Seller receives in total | " + " | ".join(m(of[c]["seller"]["total"]) for c in "ABC") + " |",
         "| Closing | " + " | ".join(day(of[c]["close"]) if of[c]["close"] else f"about month {of['C']['vars']['term_months']}" for c in "ABC") + " |", "",
         "Seller figures are after Washington excise tax and their escrow and title costs, before paying off any loan; B's total includes the note interest.", "",
         "## Documents", "", "| Document | A | B | C | Key terms | Where it comes from |", "| --- | --- | --- | --- | --- | --- |"]
    for d in pk["documents"]:
        if d["offers"]:
            mark = "if needed" if d["optional"] else "yes"
            L.append(f"| {d['name']} | " + " | ".join(mark if c in d["offers"] else "" for c in "ABC") + f" | {d['terms']} | {d['source']} |")
    L += ["", "Also in the library for other deals: " + "; ".join(f"{d['name'].lower()} ({d['use'][0].lower() + d['use'][1:]})" for d in pk["documents"] if not d["offers"]) + ".", ""]
    for c in "ABC":
        x = of[c]
        L += [f"## Term sheet · {c}, {NAMES[c]}", ""]
        L += [f"{i}. **{k['title']}.** {k['text']}" + (f" *({'; '.join(k['refs'])})*" if k["refs"] else "") for i, k in enumerate(x["clauses"], 1)]
        if c == "B" and pk["releases"]:
            L += ["", f"Partial release schedule (note {x['vars']['note']}, lots released at {x['vars']['release_pct']}% of their share; values from the underwriting):", "",
                  "| Parcel | Expected sale | Share of the note | Release price | Note balance after |", "| --- | --- | --- | --- | --- |"]
            L += [f"| {r['parcel']} | {m(r['sale'])} | {m(r['share'])} | {m(r['release'])} | {m(r['balance'])} |" for r in pk["releases"]]
        L.append("")
    cal = {c: dict(of[c]["calendar"]) for c in "ABC"}
    first = {}                                   # each deadline sorted by its earliest date across the offers
    for c in "ABC":
        for k, d in of[c]["calendar"]:
            if not isinstance(d, str): first[k] = min(first.get(k, d), d)
    labels = sorted(first, key=lambda k: first[k])
    L += [f"## Calendar (mutual acceptance {day(pk['accept'])})", "", "| Deadline | A | B | C |", "| --- | --- | --- | --- |"]
    L += [f"| {k} | " + " | ".join(day(cal[c][k]) if k in cal[c] else "" for c in "ABC") + " |" for k in labels]
    L += ["", "Business days skip weekends but not holidays; escrow confirms every date. Pass `--accept YYYY-MM-DD` for the real date.", "",
          "## Due diligence (SOP 5)", "", "| Item | Who | Due (A, B) | Due (C) | Known now |", "| --- | --- | --- | --- | --- |"]
    L += [f"| {d['item']} | {d['who']} | {day(d['due_ab'])} | {day(d['due_c'])} | {d['known']} |" for d in pk["due_diligence"]]
    L += ["", "## Closing (SOP 5)", ""] + [f"- [ ] {x['item']} ({', '.join(x['offers'])})" for x in pk["closing"]]
    L += ["", "## Questions for your attorney", ""] + [f"- {q['q']} ({', '.join(q['offers'])})" for q in pk["questions"]]
    L += ["", "## Washington rules behind these terms", ""]
    L += [f"- [{l['cite']}]({l['url']}): {l['rule']}. " + (f"Read {l['read']}." if l["read"] else "Cited in the plan; not re-read.") for l in pk["law"]]
    L += ["", f"Library {pk['library_updated']} (hub/contract_library.json). NWMLS forms are licensed: get them through a broker, or have the attorney draft."]
    return "\n".join(L)


def loi(pk):
    of = pk["offers"]; a, b, c = (of[k]["vars"] for k in "ABC"); split = pk["conditions"]["split"]
    n_lots = len(pk["releases"]) or None
    plan = (f"My plan is to divide the lot through the City's short plat process" + (f" into {n_lots} lots" if n_lots else "") + ", renovate the house and sell. "
            "That is why options B and C can pay more: they cost me less while the City reviews the plat.") if split else \
           f"My plan: {pk['plan'][0].lower() + pk['plan'][1:]}. Options B and C can pay more because they cost me less while the permits are in review."
    L = [f"# Letter of intent (draft) · {pk['address']}", "",
         "> Draft for your attorney to review before you send it. Fill in the bracketed fields yourself; the kit never adds names. "
         "Mail it to the property addressed to the owner, or hand it over after you have talked.", "", "[Date]", "",
         f"To the owner of {pk['address']}, {pk['city']}, WA {a['zip']} (King County parcel {a['pin_fmt']})", "", "Dear Owner,", "",
         f"I would like to buy your property at {pk['address']}. Rather than one number, here are three ways to do it, so you can pick the one that "
         "suits you: a quick sale, a higher price paid over time, or a higher price paid later.", "",
         "| | A · Quick sale | B · You finance part of the price | C · Option, paid later |", "| --- | --- | --- | --- |",
         f"| Price | {a['price']} | {b['price']} | {c['price']} |",
         f"| When you are paid | All at closing, {a['close_days']} days after we sign | {b['down']} at closing; the rest with {b['rate']}% interest "
         + ("as each lot and the house sell" if split else "when I sell") + f", all within {b['balloon']} months | {c['fee']} when we sign; "
         f"the rest at closing in about {c['term_months']} months |",
         f"| You keep at closing* | {m(of['A']['seller']['at_close'])} | {m(of['B']['seller']['at_close'])} | {m(of['C']['seller']['at_close'])} (plus {c['fee']} at signing) |",
         f"| You receive in total* | {m(of['A']['seller']['total'])} | {m(of['B']['seller']['total'])} (with interest) | {m(of['C']['seller']['total'])} |",
         "| Until closing | You move when it closes | You move when it closes | You stay in (or keep renting) the house |", "",
         "\\* After Washington excise tax and your share of escrow and title, before paying off any loan. There is no real estate commission: I am buying directly.", "",
         plan, "", "What all three have in common:", "",
         "- I buy the property as it is. You make no repairs; just remove your belongings.",
         f"- I take {a['feas_days']} days to confirm with the City and my consultants that the plan works. "
         f"My earnest money ({a['earnest']} in A) is held by escrow and refundable during that time (in C, the option fee is held the same way).",
         "- You give me the seller disclosure statement (Form 17)" + (" and, because the house was built before 1978, the lead-paint disclosure." if pk["conditions"]["pre1978"] else "."),
         "- I pay the escrow fee; you pay the excise tax and the owner's title policy, as is customary.", "",
         f"In B, the balance is secured by a first deed of trust on the property, and each lot is released as it sells at {b['release_pct']}% of its share. "
         f"In C, the option is recorded so it is secure for both of us; you sign the City applications (I pay every fee), and if I do not buy, you keep "
         "the option fee and get copies of the survey and reports.", "",
         "This letter is not a contract, and neither of us is bound by it. If one of these works for you, we would sign a purchase and sale agreement "
         "(or an option agreement) prepared or reviewed by attorneys. I encourage you to have your own attorney or adviser look at it, especially for B or C.", "",
         "I am glad to talk it through whenever suits you.", "", "Sincerely,", "", "[Your name or company]", "[Phone] · [Email]"]
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("pin")
    ap.add_argument("--step", choices=["open", "max"], default="open", help="price each offer at the opening step or the top of its range")
    ap.add_argument("--accept", help="date of mutual acceptance, YYYY-MM-DD (default: a week from today)")
    a = ap.parse_args()
    print(markdown(package(a.pin, a.step, a.accept)))
