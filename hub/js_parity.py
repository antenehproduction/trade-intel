"""Parity check for the JavaScript underwriting (Unified Deal Map, build step 4): run ArchDraw's lib/underwrite.js on every
lot with an offer and compare it with this kit's Python (data/hub/underwrite/<pin>.json and data/hub/deals/<pin>.json).

  python -m hub.js_parity --archdraw <ArchDraw repo>          (needs node on the PATH)
  python -m hub.js_parity --archdraw <ArchDraw repo> --fixture <file> --n 12     (also write a small fixture for ArchDraw's tests)

Each lot's inputs are its screen card, its comps (only the fields the underwriting reads), the rates its underwriting used and
its price. Prices (ceilings, the exception, offers A/B/C) must agree within $1,000 and money within $2; the JavaScript's
dealSystem settings must equal hub/config.py. Exit 1 on any difference."""
import argparse, glob, json, os, re, subprocess, sys, tempfile

from .config import BUILD_EXCEPTION, COSTS, CRITERIA, HUB, OFFER

HERE = os.path.dirname(os.path.abspath(__file__))
PRICE_TOL, MONEY_TOL = 1000, 2


def slim_products(cp):
    keep = []
    for g in cp["products"]:
        if "error" in g: keep.append(dict(product=g["product"], error=g["error"])); continue
        r = g.get("rents") or {}
        keep.append(dict(product=g["product"], base=g.get("base"), subject=dict(sf=(g.get("subject") or {}).get("sf")),
                         rents=dict(base=r.get("base"), zestimate=r.get("zestimate"), hud=r.get("hud")),
                         rates=dict(pct={k: ((g.get("rates") or {}).get("pct") or {}).get(k, 0) for k in ("ln_lot", "ln_sf")}),
                         per_home=g.get("per_home"), per_sf=g.get("per_sf")))
    return keep


def inputs_for(pin):
    sc = json.load(open(os.path.join(HUB, "screens", f"{pin}.json")))
    cp = json.load(open(os.path.join(HUB, "comps", f"{pin}.json")))
    uw = json.load(open(os.path.join(HUB, "underwrite", f"{pin}.json")))
    m = re.search(r"30-year ([\d.]+)%.*?prime ([\d.]+)%", uw["rates"])
    return dict(pin=pin, address=sc["address"], city=sc["city"], zone=sc["zone"], facts=sc["facts"], rules=sc["rules"], quick=sc["quick"],
                site={k: (sc.get("site") or {}).get(k) for k in ("corner", "link_ft")}, checks=sc["checks"], products=slim_products(cp),
                rates=dict(r30=float(m.group(1)) / 100, prime=float(m.group(2)) / 100), price=uw["price"]), uw


def expected(uw, deal):
    st = {}
    for s in uw["strategies"]:
        b = s["cases"]["base"]
        st[s["key"]] = dict(kind=b["kind"], net=b.get("net"), cost=b["cost"], gross=b["gross"], max=s["max"]["base"], owner_ceiling=s["max"]["owner"]["ceiling"],
                            stress_net=s["cases"]["stress"].get("net"), exception=(s.get("exception") or {}).get("ceiling") if "exception" in s else None)
    o = (deal or {}).get("offer")
    key = next((s["key"] for s in uw["strategies"] if o and s["cases"]["base"]["name"] == o["strategy"]), None)
    return dict(strategies=st, key=key, menu=o and dict(ceiling=o["ceiling"], options=[dict(code=x["code"], max=x["max"], own=x["own"], seller_at_close=x["seller_at_close"]) for x in o["options"]]))


def compare(pin, exp, got):
    bad = []
    def near(a, b, tol, what):
        if a is None and b is None: return
        if a is None or b is None or abs(a - b) > tol: bad.append(f"{what}: python {a}, js {b}")
    if "error" in got: return [f"js error: {got['error']}"]
    if set(exp["strategies"]) != set(got["strategies"]): bad.append(f"strategies: python {sorted(exp['strategies'])}, js {sorted(got['strategies'])}")
    for k, e in exp["strategies"].items():
        g = got["strategies"].get(k)
        if not g: continue
        for f in ("net", "cost", "gross", "stress_net"): near(e.get(f), g.get(f), MONEY_TOL, f"{k} {f}")
        for f in ("rule_70", "rule_65", "net_250k", "roc_20", "profit_bar", "ceiling"): near(e["max"].get(f), g["max"].get(f), PRICE_TOL, f"{k} {f}")
        near(e["owner_ceiling"], g["owner_ceiling"], PRICE_TOL, f"{k} owner ceiling")
        if k.startswith("build") and e["kind"] == "sell": near(e["exception"], g["exception"], PRICE_TOL, f"{k} exception")
    if exp["key"] != got["key"]: bad.append(f"offer plan: python {exp['key']}, js {got['key']}")
    if exp["menu"] and got["menu"] and exp["key"] == got["key"]:
        near(exp["menu"]["ceiling"], got["menu"]["ceiling"], PRICE_TOL, "offer ceiling")
        for a, b in zip(exp["menu"]["options"], got["menu"]["options"]):
            near(a["max"], b["max"], PRICE_TOL, f"offer {a['code']} price")
            near(a["seller_at_close"], b["seller_at_close"], PRICE_TOL, f"offer {a['code']} seller at close")
            for f in ("cost", "net"): near(a["own"][f], b["own"][f], PRICE_TOL, f"offer {a['code']} own {f}")
    elif bool(exp["menu"]) != bool(got["menu"]): bad.append(f"offer menu: python {'yes' if exp['menu'] else 'none'}, js {'yes' if got['menu'] else 'none'}")
    return bad


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--archdraw", required=True); ap.add_argument("--fixture"); ap.add_argument("--n", type=int, default=12)
    a = ap.parse_args()
    pins = sorted(os.path.basename(f)[:10] for f in glob.glob(os.path.join(HUB, "deals", "*.json")))
    inputs, exp = [], {}
    for pin in pins:
        if not all(os.path.exists(os.path.join(HUB, d, f"{pin}.json")) for d in ("screens", "comps", "underwrite")): continue
        inp, uw = inputs_for(pin); deal = json.load(open(os.path.join(HUB, "deals", f"{pin}.json")))
        inputs.append(inp); exp[pin] = expected(uw, deal)
    tmp = tempfile.mkdtemp(prefix="js_parity_")
    fi, fo = os.path.join(tmp, "inputs.json"), os.path.join(tmp, "out.json")
    json.dump(inputs, open(fi, "w"))
    subprocess.run(["node", os.path.join(HERE, "js_parity_run.js"), a.archdraw, fi, fo], check=True)
    got = json.load(open(fo))
    want = dict(criteria={k: CRITERIA[k] for k in got["settings"]["criteria"]}, costs=json.loads(json.dumps(COSTS)), offer=OFFER, buildException=BUILD_EXCEPTION)
    drift = [k for k in want if json.dumps(want[k], sort_keys=True) != json.dumps(got["settings"][k], sort_keys=True)]
    if got.get("model") != "itemized": drift.append(f"model is {got.get('model')}, parity needs itemized")
    fails = {pin: compare(pin, exp[pin], got["lots"].get(pin, {"error": "missing"})) for pin in exp}
    fails = {p: f for p, f in fails.items() if f}
    n = len(exp); print(f"{n} lots; {n - len(fails)} match the Python; {len(fails)} differ" + (f"; settings differ: {', '.join(drift)}" if drift else "; settings match hub/config.py"))
    for p, f in list(fails.items())[:15]: print(" ", p, "; ".join(f[:4]))
    if a.fixture:      # a small set spanning every strategy, for ArchDraw's own test
        chosen, seen = [], set()
        for inp in inputs:
            ks = set(exp[inp["pin"]]["strategies"]) | {exp[inp["pin"]]["key"]}
            if ks - seen or len(chosen) < 4: chosen.append(inp); seen |= ks
            if len(chosen) >= a.n: break
        def anon(i, n):     # the fixture goes into the ArchDraw repo: no parcel number or address beside your ceilings
            return dict(i, pin=f"lot-{n}", address=f"Lot {n}", checks=[dict(c, detail="") for c in i["checks"]])
        json.dump(dict(note="Made by the trade-intel kit's hub/js_parity.py: inputs and the Python's results for a few real lots, parcel and address removed.",
                       lots=[dict(input=anon(i, n), expected=exp[i["pin"]]) for n, i in enumerate(chosen, 1)]), open(a.fixture, "w"), indent=1)
        print("fixture:", len(chosen), "lots covering", sorted(seen - {None}))
    sys.exit(1 if fails or drift else 0)


if __name__ == "__main__":
    main()
