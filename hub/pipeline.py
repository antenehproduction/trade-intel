"""Pipeline (Phase 6): one deal record per lot, from lead to closing: stage, call, grade, decisions, tasks, documents and the next step.

  python -m hub.pipeline add 2826049121 --source "target list" --why "corner NR lot, owner 28 years"   (screens it if there is no screen)
  python -m hub.pipeline add "2201 NE 120th St" --source "drive for dollars"
  python -m hub.pipeline decide 2826049121 watch --follow 2026-12-01 --reason "needs 15-25% off"     (SOP 1: pursue, watch or reject)
  python -m hub.pipeline mark 2826049121 --grade B --bucket review --tag split --untag flip              (your grade, bucket and tags; --grade auto)
  python -m hub.pipeline stage 2826049121 negotiating --note "owner likes C"
  python -m hub.pipeline stage 2826049121 "under contract" --offer C --accept 2026-11-03            (adds the calendar and due-diligence tasks)
  python -m hub.pipeline task 2826049121 "Book the SDCI coaching session" --due 2026-11-05
  python -m hub.pipeline done 2826049121 3
  python -m hub.pipeline doc 2826049121 "title commitment" "C:/deals/2201/title.pdf"
  python -m hub.pipeline import king-county-deals-2026-10-27.csv      (the map's CSV downloads, a pull of the map's lists, or a batch screen)
  python -m hub.pipeline screen                                         (screens every lead that has no screen card, four at a time)
  python -m hub.pipeline board                                          (refreshes every record; writes board.json and board.md)
  python -m hub.board_server                                            (the board in your own browser at http://127.0.0.1:8770)
  python -m hub.pipeline show 2826049121
Records live in data/hub/pipeline/<pin>.json; the board page on claude.ai is filled from board.json. The stage moves forward on its own as the
screen, comps, underwriting and offer memo appear; negotiating, under contract, closing and owned are your calls. Studied deals get the rubric's
grade (config GRADING) until you grade them yourself; buckets (Close, Review, On hold) are yours alone. Nothing here holds owner or
taxpayer names, and your free-text notes stay in the kit (the board page shows numbers, stages, tasks and next steps).
"""
import argparse, csv, datetime as dt, glob, json, os, re

from .config import GRADING as G, HUB

PIPE = os.path.join(HUB, "pipeline")
STAGES = ["lead", "screened", "study", "offer", "negotiating", "under contract", "closing", "owned"]
SIDE = ["watch", "not interested", "lost"]
OUTPUTS = [("screen card", "screens", ""), ("comps", "comps", ""), ("underwriting", "underwrite", ""), ("offer memo", "deals", ""),
           ("loan memo", "loans", ""), ("offer package", "contracts", ""), ("letter of intent", "contracts", "_loi")]
EVIDENCE = {"screen card": "screened", "comps": "study", "underwriting": "study", "offer memo": "offer"}
REFRESH = {"screen card": "screen", "comps": "comps", "underwriting": "underwrite", "offer memo": "structure"}
C_LABELS = {"Earnest money (C: option fee) into escrow": "Option fee into escrow",
            "Feasibility ends: waive or walk (C: option fee goes to the seller)": "Option fee goes to the seller (non-refundable after this)"}
STALE_DAYS = 30                                  # SOP 6: no study older than a month
TAGS = {"brrrr": "BRRRR", "flip": "Fix & flip", "hold": "Buy & hold", "hack": "House hack", "build": "New build / spec", "teardown": "Teardown rebuild",
        "split": "Lot split / short plat", "middle": "Middle housing", "adu": "ADU / DADU", "assemble": "Assemblage", "seller": "Seller financing",
        "subto": "Subject-to", "nomoney": "No money down", "lease": "Lease option", "wholesale": "Wholesale"}       # the map's strategy tags
WHY = {"": "No reason", "price": "Price / numbers", "location": "Location", "site": "Lot, slope or access", "zoning": "Zoning",
       "condition": "Condition", "owner": "Owner won't sell", "other": "Other"}                                     # the map's reject reasons
BUCKETS = {"close": ("Close", "work it to a signed deal"), "review": ("Review", "needs your look before the next step"),
           "hold": ("On hold", "parked until you move it")}                  # your own sorting, separate from the stage
today = dt.date.today


def path(pin): return os.path.join(PIPE, f"{pin}.json")


def street(a):              # "2201 NE 120TH ST" -> "2201 NE 120th St"
    return " ".join(w if w in ("N", "S", "E", "W", "NE", "NW", "SE", "SW") else w.lower() if w[0].isdigit() else w.capitalize() for w in (a or "").split())


def load(pin):
    return json.load(open(path(pin), encoding="utf-8")) if os.path.exists(path(pin)) else None


def save(r):
    os.makedirs(PIPE, exist_ok=True)
    json.dump(r, open(path(r["pin"]), "w", encoding="utf-8"), indent=1, default=str)


def new(pin, **kw):
    r = dict(pin=pin, address="", city="", source="", why="", logged=str(today()), stage="lead", stage_since=str(today()), call=None,
             grade=None, grade_by=None, bucket=None, tags=[], note="", follow_up=None, reason=None, offer=None, history=[], tasks=[], docs=[])
    r.update({k: v for k, v in kw.items() if v is not None}); log(r, "logged", r["source"])
    return r


def log(r, event, note=""):
    r["history"].append(dict(date=str(today()), event=event, note=note or ""))


def move(r, stage, note=""):
    if stage == r["stage"]: return
    log(r, f"{r['stage']} -> {stage}", note); r["stage"], r["stage_since"] = stage, str(today())


def get(pin):
    r = load(pin)
    if not r: raise SystemExit(f"No deal record for {pin}: python -m hub.pipeline add {pin}")
    return r


def rd(sub, pin, suffix=""):
    f = os.path.join(HUB, sub, f"{pin}{suffix}.json")
    return json.load(open(f, encoding="utf-8")) if os.path.exists(f) else None


def outputs(pin):
    """which hub documents exist for the lot, with their dates"""
    have = {}
    for name, sub, sfx in OUTPUTS:
        f = os.path.join(HUB, sub, f"{pin}{sfx}.md")
        if os.path.exists(f): have[name] = dict(path=os.path.relpath(f, os.path.dirname(HUB)).replace("\\", "/"),
                                                date=dt.date.fromtimestamp(os.path.getmtime(f)))
    return have


def add_task(r, text, due=None, src="you"):
    n = max([t["id"] for t in r["tasks"]] + [0]) + 1
    r["tasks"].append(dict(id=n, text=text, due=str(due) if due else None, done=None, src=src))


# ---------- refresh: stage from the evidence, numbers, next step ----------
def refresh(r):
    pin = r["pin"]; have = outputs(pin); sc, dl = rd("screens", pin), rd("deals", pin)
    if sc:
        r["address"] = r["address"] or sc["address"]; r["city"] = sc["city"] or r["city"]; r["call"] = sc["call"]   # the latest screen spells the city right
    r["address"] = street(re.sub(r"\s+\d{5}$", "", r["address"] or ""))         # the map adds the ZIP to its addresses
    if r["stage"] in STAGES:                                     # forward only, and only through the early stages
        ev = max([STAGES.index(EVIDENCE[k]) for k in have if k in EVIDENCE] + [0])
        if ev > STAGES.index(r["stage"]) and STAGES.index(r["stage"]) < STAGES.index("negotiating"):
            move(r, STAGES[ev], "hub outputs")
    q = (sc or {}).get("quick") or {}; o = (dl or {}).get("offer") or {}
    nums = dict(likely=q.get("likely_price"), max_offer_70=q.get("max_offer_70"), plan=o.get("strategy") or q.get("best_plan"),
                ceiling=o.get("ceiling"), opening=o.get("opening"))
    if o.get("options"):
        a = next(x for x in o["options"] if x["code"] == "A"); b = max(o["options"], key=lambda x: x["max"])
        nums.update(net=a["ours"]["net"], roc=a["ours"]["roc"], cash_in=a["ours"]["cash_in"], menu={x["code"]: x["max"] for x in o["options"]},
                    best=b["max"], best_code=b["code"])
    if sc:
        from .comps import market_value
        nums["market"], nums["values"] = market_value(pin)
    uw = rd("underwrite", pin)
    if uw and not o.get("options") and not any(s["max"]["base"].get("ceiling") or (s.get("exception") or {}).get("ceiling")
                                               for s in uw["strategies"] if s["cases"]["base"]["kind"] == "sell"):
        nums["no_plan"] = True                     # the underwriting ran and no sale plan clears the bars (or the build exception) at any price
    if o.get("exception"): nums["exception"] = True
    sale = ((dl or {}).get("profile") or {}).get("last_market_sale")
    if sale and (today() - dt.date.fromisoformat(sale["date"])).days < G["recent_sale_years"] * 365.25: nums["recent_sale"] = sale
    r["rubric"], r["grade_why"] = rubric(sc, nums)
    if r.get("grade") and not r.get("grade_by"): r["grade_by"] = "you"            # grades set before the rubric (or on the map) are yours
    if r.get("grade_by") != "you": r["grade"], r["grade_by"] = r["rubric"], "rubric" if r["rubric"] else None
    stale = [k for k in ("screen card", "comps", "underwriting", "offer memo") if k in have and (today() - have[k]["date"]).days > STALE_DAYS]
    step, cmd = next_step(r, have, stale, nums)
    open_tasks = sorted([t for t in r["tasks"] if not t["done"]], key=lambda t: t["due"] or "9999")
    warn = []
    if r["stage"] == "under contract":
        feas = next((t for t in open_tasks if t["src"] == "contract" and t["text"].startswith(("Feasibility ends", "Option fee goes"))), None)
        dd = [t for t in open_tasks if t["src"] == "dd"]
        if feas and feas["due"] and dd and (dt.date.fromisoformat(feas["due"]) - today()).days <= 3:
            warn.append(f"Feasibility ends {feas['due']} with {len(dd)} due-diligence item{'s' if len(dd) > 1 else ''} open: do not waive until they are done (SOP 5)")
    if r["stage"] == "watch" and r.get("follow_up") and r["follow_up"] <= str(today()): warn.append(f"Follow-up was due {r['follow_up']}")
    flags = [c["check"] for c in (sc or {}).get("checks", []) if c["status"] != "ok"]
    return dict(have=have, numbers=nums, stale=stale, next=step, cmd=cmd, open_tasks=open_tasks, warnings=warn, flags=flags)


def k(v): return f"${v / 1000:,.0f}k"


def rubric(sc, nums):
    """the kit's grade for a studied deal (config GRADING): how close the offer menu gets to market value, less for doubt and hard stops"""
    mv, v = nums.get("market"), nums.get("values") or {}
    stops = [c["check"] for c in (sc or {}).get("checks", []) if c["status"] == "stop"]
    if nums.get("no_plan"):
        return "D", "no plan clears the profit bars at any price" + (f" (market value {k(mv)})" if mv else "") + ("; hard stop: " + ", ".join(stops).lower() if stops else "")
    if not nums.get("best"): return None, "Not graded: the grade needs the comps, underwriting and offer menu"
    if not mv: return None, "Not graded: no market value"
    fa, fb = nums["ceiling"] / mv, nums["best"] / mv
    # shown rounded down, so a fit of 84.9% never reads as the 85% line it missed
    why = [f"A {k(nums['ceiling'])} is {int(100 * fa)}% of market value {k(mv)}" + (f"; {nums['best_code']} {k(nums['best'])} reaches {int(100 * fb)}%" if nums["best_code"] != "A" else "")]
    g = "A" if fa >= G["offer_lands"] else "B" if fb >= G["offer_lands"] else "C" if fb >= G["offer_floor"] else "D"
    if len(v) > 1 and (max(v.values()) - min(v.values())) / mv > G["values_spread_max"]:
        g = "ABCDD"["ABCD".index(g) + 1]; why.append("values disagree (" + ", ".join(f"{s} {k(x)}" for s, x in v.items()) + "): confirm before relying")
    if nums.get("recent_sale"):
        g = "D"; why.append(f"sold for {k(nums['recent_sale']['price'])} in {nums['recent_sale']['date'][:7]}: a new owner rarely sells")
    if stops: g = "D"; why.append("hard stop: " + ", ".join(stops).lower())
    if nums.get("exception"): why.append("priced as a new-build exception to the 70% rule: needs your sign-off")
    return g, "; ".join(why)


def mark(r, grade=None, bucket=None, add=(), drop=()):
    """your grade, bucket and tags. grade 'auto' hands the grade back to the rubric; bucket 'none' clears it"""
    if grade:
        g = grade.strip().upper()
        if g == "AUTO": r["grade_by"] = "rubric"                 # not None: a grade with no owner reads as yours
        elif g in ("A", "B", "C", "D"): r["grade"], r["grade_by"] = g, "you"
        else: raise SystemExit("Grade must be A, B, C, D or auto")
        log(r, f"grade: {g.lower() if g == 'AUTO' else g}")
    if bucket:
        b = bucket.strip().lower(); key = next((x for x, (name, _) in BUCKETS.items() if b in (x, name.lower())), None)
        if b != "none" and not key: raise SystemExit(f"Bucket must be one of: {', '.join(v[0] for v in BUCKETS.values())}, or none")
        r["bucket"] = BUCKETS[key][0] if key else None; log(r, f"bucket: {r['bucket'] or 'none'}")
    label = lambda t: TAGS.get(t.strip().lower(), next((v for v in TAGS.values() if v.lower() == t.strip().lower()), t.strip()))
    for t in add:
        if label(t) and label(t) not in r["tags"]: r["tags"].append(label(t)); log(r, f"tag: {label(t)}")
    for t in drop:
        if label(t) in r["tags"]: r["tags"].remove(label(t)); log(r, f"untag: {label(t)}")
    refresh(r); save(r)
    return r


def next_step(r, have, stale, nums):
    pin, s = r["pin"], r["stage"]
    if s == "not interested": return f"None: not interested ({r.get('reason') or 'no reason'})", ""
    if s == "lost": return "None: lost", ""
    if s == "owned": return "Start the work; record the sale or the lease when it happens", ""
    if s == "watch":
        return (f"Follow up on {r['follow_up']}; re-run the screen first" if r.get("follow_up") else "Set a follow-up date",
                f"python -m hub.pipeline decide {pin} watch --follow YYYY-MM-DD" if not r.get("follow_up") else f"python -m hub.screen {pin}")
    if stale and s in ("study", "offer", "negotiating"):
        k = stale[0]; return f"Refresh the {k} (over a month old), then everything after it", f"python -m hub.{REFRESH[k]} {pin}"
    if s == "lead": return "Screen it (SOP 1)", f"python -m hub.screen {pin}"
    if s == "screened":
        c = r.get("call")
        if c == "Reject": return "Decide: reject with the reason, or say why it stays", f'python -m hub.pipeline decide {pin} reject --reason "..."'
        if c == "Watch": return "Decide: watch with a follow-up date, or pursue at a lower price", f"python -m hub.pipeline decide {pin} watch --follow YYYY-MM-DD"
        return "Comps (SOP 2)", f"python -m hub.comps {pin}"
    stops = [c["check"].lower() for c in (rd("screens", pin) or {}).get("checks", []) if c["status"] == "stop"]
    if stops and s in ("study", "offer"):
        return (f"Hard stop from the screen ({', '.join(stops)}): reject it, or clear the stop first (a geotech or wetland study for a "
                "critical area) before an offer", f'python -m hub.pipeline decide {pin} reject --reason "{stops[0]}"')
    if nums.get("no_plan") and s in ("study", "offer") and "underwriting" in have:
        return ("No plan clears the profit bars at any price: reject it, or watch it in case prices or costs move",
                f'python -m hub.pipeline decide {pin} reject --reason "no plan pencils"')
    for name, mod, label in (("comps", "comps", "Comps (SOP 2)"), ("underwriting", "underwrite", "Underwriting (SOP 3)"),
                             ("offer memo", "structure", "Offer menu (SOP 4)"), ("loan memo", "loans", "Loan options"),
                             ("offer package", "contracts", "Offer package and letter of intent (SOP 5)")):
        if name == "loan memo" and s in ("study", "offer") and nums.get("recent_sale"):
            x = nums["recent_sale"]
            return (f"Sold for {money(x['price'])} in {x['date'][:7]}: a new owner rarely sells, so reject it or watch it for a year",
                    f'python -m hub.pipeline decide {pin} reject --reason "recent sale"')
        if name == "loan memo" and s in ("study", "offer") and nums.get("best") and nums.get("market") and nums["best"] < G["offer_lands"] * nums["market"]:
            return (f"The best offer ({nums['best_code']}) is {int(100 * nums['best'] / nums['market'])}% of market value {money(nums['market'])}: "
                    "an offer that far under market rarely lands, so watch it with a follow-up date", f"python -m hub.pipeline decide {pin} watch --follow YYYY-MM-DD")
        if name == "loan memo" and s in ("study", "offer") and nums.get("exception") and r.get("bucket") != BUCKETS["close"][0]:
            return ("New-build exception to the 70% rule: read the three tests in the offer memo; put it in Close to go ahead (SOP 3)",
                    f"python -m hub.pipeline mark {pin} --bucket close")
        if name not in have and s in ("study", "offer"):
            return label, f"python -m hub.{mod} {pin}"
    if s in ("study", "offer"):
        return "Send the letter of intent, then log the owner's answer", f'python -m hub.pipeline stage {pin} negotiating --note "..."'
    if s == "negotiating":
        return ("Owner picks A, B or C: the attorney drafts it, then record the signed date",
                f"python -m hub.pipeline stage {pin} \"under contract\" --offer A --accept YYYY-MM-DD")
    t = next((t for t in sorted(r["tasks"], key=lambda t: t["due"] or "9999") if not t["done"]), None)
    return (f"{t['text']}" + (f" (due {t['due']})" if t["due"] else ""), f"python -m hub.pipeline done {pin} {t['id']}") if t else \
           ("Move to closing" if s == "under contract" else "Record the closing", f'python -m hub.pipeline stage {pin} {"closing" if s == "under contract" else "owned"}')


# ---------- commands ----------
def cmd_add(a):
    from .screen import find_pin
    pin = find_pin(a.lot); r = load(pin)
    if r:
        if a.source: r["source"] = a.source
        if a.why: r["why"] = a.why
        log(r, "logged again", a.source or "")
    else:
        r = new(pin, source=a.source or "", why=a.why or "")
    if not a.no_screen and not rd("screens", pin):
        from .screen import screen
        s = screen(pin); r["address"], r["city"], r["call"] = s["address"], s["city"], s["call"]
    finish(r)


def finish(r):
    refresh(r); save(r); print(show(r))


def cmd_decide(a):
    r = get(a.pin)
    if a.grade: r["grade"], r["grade_by"] = a.grade.upper(), "you"
    if a.call == "pursue":
        if r["stage"] in SIDE or STAGES.index(r["stage"]) < STAGES.index("study"): move(r, "study", a.reason or "pursue")
    elif a.call == "watch":
        if not a.follow: raise SystemExit("Watch needs a follow-up date: --follow YYYY-MM-DD (SOP 1)")
        r["follow_up"] = a.follow; move(r, "watch", a.reason or "")
        add_task(r, "Follow up: re-run the screen and call the owner", a.follow, "watch")
    else:
        r["reason"] = a.reason or "no reason"; move(r, "not interested", r["reason"])
    log(r, f"decision: {a.call}", a.reason or ""); finish(r)


def cmd_mark(a):
    print(show(mark(get(a.pin), a.grade, a.bucket, a.tag, a.untag)))


def cmd_stage(a):
    r = get(a.pin); st = a.stage.lower()
    if st not in STAGES + SIDE: raise SystemExit(f"Stage must be one of: {', '.join(STAGES + SIDE)}")
    if st == "under contract":
        if not (a.offer and a.accept): raise SystemExit("Under contract needs --offer A|B|C and --accept YYYY-MM-DD (the mutual acceptance date)")
        from .contracts import package
        pk = package(r["pin"], a.step, a.accept); code = a.offer.upper(); x = pk["offers"][code]
        r["offer"] = dict(code=code, accept=a.accept, step=a.step, price=x["price"])
        r["tasks"] = [t for t in r["tasks"] if t["done"] or t["src"] not in ("contract", "dd")]     # a new date replaces the old schedule
        for label, d in x["calendar"]:
            if label.startswith("Mutual acceptance"): continue
            add_task(r, C_LABELS.get(label, label) if code == "C" else re.sub(r" \(C: [^)]*\)", "", label), None if isinstance(d, str) else d, "contract")
        for d in pk["due_diligence"]:
            due = d["due_c"] if code == "C" else d["due_ab"]
            add_task(r, d["item"] + (f" ({due})" if isinstance(due, str) else ""), None if isinstance(due, str) else due, "dd")
    if st == "closing":
        lib = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "contract_library.json"), encoding="utf-8"))
        code = (r.get("offer") or {}).get("code", "A")
        for c in lib["closing"]:
            if code in c["offers"]: add_task(r, c["item"], None, "closing")
    if st == "not interested": r["reason"] = a.note or r.get("reason")
    move(r, st, a.note or ""); finish(r)


def cmd_task(a):
    r = get(a.pin); add_task(r, a.text, a.due); finish(r)


def cmd_done(a):
    r = get(a.pin); t = next((t for t in r["tasks"] if t["id"] == a.id), None)
    if not t: raise SystemExit(f"No task {a.id} on {a.pin}")
    t["done"] = str(today()); log(r, "done", t["text"]); finish(r)


def cmd_doc(a):
    r = get(a.pin); r["docs"].append(dict(kind=a.kind, where=a.where, added=str(today()))); log(r, "document", a.kind); finish(r)


def map_entries(f):
    """the map's lists: its CSV downloads, or a JSON pull of its store ({pin: entry}, or bucket documents {"p": {pin: entry}})"""
    if f.lower().endswith(".csv"):
        rows = list(csv.DictReader(open(f, encoding="utf-8-sig")))
        if rows and "call" in rows[0]: return "batch", rows
        out = {}
        for x in rows:
            pin = re.sub(r"\D", "", x.get("PIN", ""))
            if "Deal grade" in x:
                out[pin] = dict(s="d", g=x["Deal grade"] or None, tg=[t.strip() for t in (x.get("Strategies") or "").split(";") if t.strip()],
                                n=x.get("Notes") or "", a=x.get("Address"), c=x.get("City"), t=x.get("Saved"))
            else:
                out[pin] = dict(s="r", w=x.get("Reason") or "", a=x.get("Address"), c=x.get("City"), t=x.get("Rejected"))
        return "map", out
    j = json.load(open(f, encoding="utf-8"))
    docs = j.get("docs", j) if isinstance(j, dict) else j
    if isinstance(docs, list):
        out = {}
        for d in docs: out.update((d.get("data", d) or {}).get("p", {}))
        return "map", out
    return "map", docs.get("p", docs)


def cmd_import(a):
    kind, data = map_entries(a.file); n = dict(new=0, updated=0, skipped=0)
    if kind == "batch":
        calls = {c.strip() for c in a.calls.split(",")}
        for x in data:
            if x["call"] not in calls: continue
            r = load(x["pin"])
            if r: n["skipped"] += 1; continue
            r = new(x["pin"], address=x["addr"], source="target list", why=x["why"], call=x["call"]); move(r, "screened", "batch screen")
            refresh(r); save(r); n["new"] += 1
    else:
        for pin, e in data.items():
            if not re.fullmatch(r"\d{10}", pin): continue
            r = load(pin); existed = r is not None; tags = [TAGS.get(t, t) for t in e.get("tg") or []]
            if e.get("s") == "r":
                why = WHY.get(e.get("w") or "", e.get("w") or "No reason")
                if r and r["stage"] not in ("lead", "screened", "watch", "not interested"): n["skipped"] += 1; continue   # an active deal is your call
                r = r or new(pin, address=e.get("a") or "", city=e.get("c") or "", source="map")
                r["reason"] = why; move(r, "not interested", f"map: {why}")
            else:
                r = r or new(pin, address=e.get("a") or "", city=e.get("c") or "", source="map")
                if e.get("g"): r["grade"], r["grade_by"] = e["g"], "you"
                r["tags"] = tags or r["tags"]; r["note"] = e.get("n") or r["note"]
            n["updated" if existed else "new"] += 1
            refresh(r); save(r)
    print(f"Imported from {os.path.basename(a.file)}: {n['new']} new, {n['updated']} updated, {n['skipped']} left alone (already further along)")


def cmd_screen(a):
    """SOP 1 for every lead that has no screen card yet (or the PINs given), four at a time"""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from .screen import screen, target_row
    todo = a.pins or [r["pin"] for r in records() if r["stage"] == "lead" and not rd("screens", r["pin"])]
    if not todo: print("Every lead has a screen card."); return
    print(f"screening {len(todo)} leads", flush=True); target_row(todo[0])     # load the shared tables once, before the threads start
    calls = {}
    with ThreadPoolExecutor(4) as ex:
        jobs = {ex.submit(screen, pin): pin for pin in todo}
        for i, j in enumerate(as_completed(jobs), 1):
            pin = jobs[j]
            try: calls[pin] = j.result()["call"]
            except Exception as e: calls[pin] = f"error: {str(e)[:80]}"
            if i % 10 == 0 or i == len(todo): print(f"  {i}/{len(todo)} done", flush=True)
    for pin, c in calls.items():
        r = load(pin)
        if r and not c.startswith("error"): refresh(r); save(r)
    for c in sorted(set(calls.values())): print(f"{c}: {sum(v == c for v in calls.values())}")

def records():
    return [json.load(open(f, encoding="utf-8")) for f in sorted(glob.glob(os.path.join(PIPE, "[0-9]" * 10 + ".json")))]


def build():
    """refresh every record; the board, one row per deal and one per item due"""
    deals, today_list = [], []
    for r in records():
        x = refresh(r); save(r)
        nxt = x["open_tasks"][:3]
        deals.append(dict(pin=r["pin"], address=r["address"], city=r["city"], stage=r["stage"], since=r["stage_since"], call=r["call"],
                          grade=r["grade"], grade_by=r.get("grade_by"), rubric=r.get("rubric"), grade_why=r.get("grade_why") or "",
                          bucket=r.get("bucket"), tags=r["tags"], source=r["source"], follow_up=r.get("follow_up"), reason=r.get("reason"),
                          offer=r.get("offer"), numbers=x["numbers"], next=x["next"], cmd=x["cmd"], warnings=x["warnings"], stale=x["stale"], flags=x["flags"],
                          docs=sorted(x["have"]) + [d["kind"] for d in r["docs"]],
                          tasks=[dict(text=t["text"], due=t["due"]) for t in nxt], open_tasks=len(x["open_tasks"]),
                          note=r.get("note") or "", updated=max([h["date"] for h in r["history"]] + [r["logged"]])))
        for t in x["open_tasks"]:
            if t["due"] and t["due"] <= str(today() + dt.timedelta(7)): today_list.append(dict(pin=r["pin"], address=r["address"], text=t["text"], due=t["due"]))
        today_list += [dict(pin=r["pin"], address=r["address"], text=w, due=str(today())) for w in x["warnings"]]
    today_list.sort(key=lambda t: t["due"])
    counts = {s: sum(d["stage"] == s for d in deals) for s in STAGES + SIDE}
    board = dict(made=str(today()), stages=STAGES, side=SIDE, counts=counts, deals=deals, due=today_list)
    # one row per deal and one per item due: no notes, reasons typed by hand or owner details (the claude.ai board shows these rows)
    order = STAGES + SIDE; n = lambda d, k: d["numbers"].get(k)
    rows = [dict(pin=d["pin"], address=d["address"] or d["pin"], city=d["city"], stage=d["stage"], stage_order=order.index(d["stage"]),
                 since=d["since"], call=d["call"] or "", grade=d["grade"] or "", grade_by=d["grade_by"] or "", grade_why=d["grade_why"],
                 bucket=d["bucket"] or "", tags=", ".join(d["tags"]), plan=n(d, "plan") or "",
                 likely=n(d, "likely"), market=n(d, "market"), ceiling=n(d, "ceiling"), best=n(d, "best"), opening=n(d, "opening"), net=n(d, "net"), cash_in=n(d, "cash_in"),
                 next_step=d["next"], next_task=d["tasks"][0]["text"] if d["tasks"] else "", next_due=(d["tasks"][0]["due"] if d["tasks"] else None) or "",
                 open_tasks=d["open_tasks"], flags=", ".join(d["flags"]), stale=", ".join(d["stale"]), updated=d["updated"])
            for d in sorted(deals, key=lambda d: (order.index(d["stage"]), d["address"]))]
    due = [dict(key=f"{t['pin']}-{i}", due=t["due"], pin=t["pin"], address=t["address"] or t["pin"], item=t["text"]) for i, t in enumerate(today_list)]
    return board, rows, due


def cmd_board(a):
    board, rows, due = build()
    os.makedirs(PIPE, exist_ok=True)
    json.dump(board, open(os.path.join(PIPE, "board.json"), "w", encoding="utf-8"), indent=1, default=str)
    open(os.path.join(PIPE, "board.md"), "w", encoding="utf-8").write(board_md(board))
    json.dump(rows, open(os.path.join(PIPE, "board_deals.json"), "w", encoding="utf-8"), indent=1, default=str)
    with open(os.path.join(PIPE, "board_due.csv"), "w", newline="", encoding="utf-8") as fh:   # CSV, so an empty week still has its columns
        w = csv.DictWriter(fh, fieldnames=["key", "due", "pin", "address", "item"]); w.writeheader(); w.writerows(due)
    print(board_md(board))


def money(v): return f"${v:,.0f}" if v else "—"


def board_md(b):
    L = [f"# Deal pipeline · {b['made']}", "", " · ".join(f"{s}: {b['counts'][s]}" for s in b["stages"] + b["side"] if b["counts"][s]), "",
         "## Due in the next 7 days", ""]
    L += [f"- {t['due']} · {t['address'] or t['pin']}: {t['text']}" for t in b["due"]] or ["- Nothing due."]
    for s in b["stages"] + b["side"]:
        ds = [d for d in b["deals"] if d["stage"] == s]
        if not ds: continue
        L += ["", f"## {s[0].upper() + s[1:]} ({len(ds)})", "", "| Lot | Call | Grade | Bucket | Plan | Ceiling | Next step |", "| --- | --- | --- | --- | --- | --- | --- |"]
        L += [f"| {d['address'] or d['pin']} ({d['pin']}) | {d['call'] or ''} | {d['grade'] or ''}{'' if d['grade_by'] != 'you' else ' (yours)'} | "
              f"{d['bucket'] or ''} | {d['numbers'].get('plan') or ''} | "
              f"{money(d['numbers'].get('ceiling'))} | {d['next']}" + (f" `{d['cmd']}`" if d["cmd"] else "") + " |" for d in ds]
    return "\n".join(L)


def show(r):
    x = refresh(r); n = x["numbers"]
    L = [f"# {r['address'] or r['pin']}, {r['city']} · {r['stage']} since {r['stage_since']}", "",
         f"PIN {r['pin']} · source: {r['source'] or '—'} · call: {r['call'] or '—'} · grade: {r['grade'] or '—'}"
         + (" (yours)" if r.get("grade_by") == "you" else " (rubric)" if r["grade"] else "") + (f" · bucket: {r['bucket']}" if r.get("bucket") else "")
         + (f" · tags: {', '.join(r['tags'])}" if r["tags"] else "") + (f" · follow up {r['follow_up']}" if r.get("follow_up") else ""), ""]
    if r.get("grade_why"): L += [f"Rubric{' grade ' + r['rubric'] if r.get('rubric') else ''}: {r['grade_why']}.", ""]
    if r.get("why"): L += [f"Why it came up: {r['why']}", ""]
    if n.get("ceiling"):
        L += [f"Plan: {n['plan']} · ceiling {money(n['ceiling'])}, open at {money(n['opening'])} · likely {money(n['likely'])}"
              + (f" · net at the top {money(n['net'])} ({n['roc']}%), cash in {money(n['cash_in'])}" if n.get("net") else ""), ""]
    elif n.get("likely"): L += [f"Likely price {money(n['likely'])} · 70% max offer {money(n['max_offer_70'])} · {n.get('plan') or ''}", ""]
    if r.get("offer"): L += [f"Offer {r['offer']['code']} at {money(r['offer']['price'])}, mutual acceptance {r['offer']['accept']}", ""]
    L += [f"**Next:** {x['next']}" + (f"  \n`{x['cmd']}`" if x["cmd"] else ""), ""] + [f"> {w}" for w in x["warnings"]]
    if x["stale"]: L.append(f"> Over a month old: {', '.join(x['stale'])} (SOP 6)")
    L += ["", "## Documents", ""] + [f"- {k}: {v['path']} ({v['date']})" for k, v in x["have"].items()] + [f"- {d['kind']}: {d['where']} ({d['added']})" for d in r["docs"]]
    L += ["", "## Tasks", ""] + [f"- [{'x' if t['done'] else ' '}] {t['id']}. {t['text']}" + (f" · due {t['due']}" if t["due"] else "") for t in r["tasks"]] or ["- None"]
    L += ["", "## History", ""] + [f"- {h['date']} {h['event']}" + (f": {h['note']}" if h["note"] else "") for h in r["history"]]
    if r.get("note"): L += ["", f"Note: {r['note']}"]
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("add"); p.add_argument("lot"); p.add_argument("--source"); p.add_argument("--why"); p.add_argument("--no-screen", action="store_true")
    p = sp.add_parser("decide"); p.add_argument("pin"); p.add_argument("call", choices=["pursue", "watch", "reject"]); p.add_argument("--reason")
    p.add_argument("--follow"); p.add_argument("--grade", choices=list("ABCDabcd"))
    p = sp.add_parser("mark"); p.add_argument("pin"); p.add_argument("--grade", help="A, B, C, D, or auto (back to the rubric)")
    p.add_argument("--bucket", help=", ".join(v[0] for v in BUCKETS.values()) + ", or none"); p.add_argument("--tag", action="append", default=[])
    p.add_argument("--untag", action="append", default=[])
    p = sp.add_parser("stage"); p.add_argument("pin"); p.add_argument("stage"); p.add_argument("--note"); p.add_argument("--offer", choices=list("ABCabc"))
    p.add_argument("--accept"); p.add_argument("--step", choices=["open", "max"], default="open")
    p = sp.add_parser("task"); p.add_argument("pin"); p.add_argument("text"); p.add_argument("--due")
    p = sp.add_parser("done"); p.add_argument("pin"); p.add_argument("id", type=int)
    p = sp.add_parser("doc"); p.add_argument("pin"); p.add_argument("kind"); p.add_argument("where")
    p = sp.add_parser("import"); p.add_argument("file"); p.add_argument("--calls", default="Pursue", help="batch screen: which calls become leads")
    p = sp.add_parser("screen"); p.add_argument("pins", nargs="*", help="default: every lead with no screen card")
    sp.add_parser("board")
    p = sp.add_parser("show"); p.add_argument("pin")
    a = ap.parse_args()
    if a.cmd == "show": print(show(get(a.pin)))
    else: globals()["cmd_" + a.cmd](a)
