"""Parity check for the comps in JavaScript (Unified Deal Map, build step 5): run ArchDraw's lib/comps.js on every studied lot
and compare it with this kit's Python results (data/hub/comps/<pin>.json).

  python -m hub.js_comps_parity --archdraw <ArchDraw repo>          (needs node; writes the data tables with hub.js_comps_data)
  python -m hub.js_comps_parity --archdraw <ArchDraw repo> --live 80   (the weekly refresh: 80 studied lots valued again in Python
                                     on today's sales file, each at its own as-of date, nothing saved; saved results come from
                                     the sales file of their day, so after a refresh they differ from the map for that reason alone)

Each lot is valued as the Python valued it: the parcel's location (data/kc/county_parcels), its Assessor facts and
neighborhood, the screen's zone, and the file's own as-of date. Per product the low / base / high values, the comps
chosen and the land figures must agree; values within $1,000. Exit 1 on any difference."""
import argparse, glob, json, os, subprocess, sys, tempfile
import numpy as np
import pandas as pd

from .config import HUB
from . import comps as C
from .gis import parcel
from .comps import subject_facts
from . import js_comps_data as data

HERE = os.path.dirname(os.path.abspath(__file__))
TOL = 1000


def plain(v):
    if isinstance(v, (np.floating, float)): return None if np.isnan(v) else float(v)
    if isinstance(v, np.integer): return int(v)
    if isinstance(v, np.bool_): return bool(v)
    return v


def input_for(c):
    pin = c["pin"]; p = parcel(pin)
    lat = sum(q[1] for q in p["ring"]) / len(p["ring"]); lng = sum(q[0] for q in p["ring"]) / len(p["ring"])
    fx = {k: plain(v) for k, v in subject_facts(pin).items()}
    sp = os.path.join(HUB, "screens", f"{pin}.json")
    zone = json.load(open(sp))["zone"] if os.path.exists(sp) else fx.get("zone")
    return dict(pin=pin, lat=lat, lng=lng, city=p["city"], zip=p["zip"], zone=zone, today=c["as_of"], facts=fx)


def compare(e, g):
    bad = []
    near = lambda a, b: (a is None and b is None) or (a is not None and b is not None and abs(a - b) <= TOL)
    if "error" in g: return [f"js error: {g['error'][:200]}"]
    ep = {x["product"]: x for x in e["products"]}; gp = {x["product"]: x for x in g["products"]}
    if list(ep) != list(gp): bad.append(f"products: python {list(ep)}, js {list(gp)}")
    for k, a in ep.items():
        b = gp.get(k)
        if not b: continue
        if ("error" in a) != ("error" in b): bad.append(f"{k}: python {a.get('error', 'ok')}, js {b.get('error', 'ok')}"); continue
        if "error" in a: continue
        for f in ("low", "base", "high") + (("per_home", "by_home") if k == "land" else ()):
            if not near(a.get(f), b.get(f)): bad.append(f"{k} {f}: python {a.get(f)}, js {b.get(f)}")
        if a.get("n") != b.get("n"): bad.append(f"{k} comps: python {a.get('n')}, js {b.get('n')}")
        ca, cb = [r["pin"] for r in a.get("comps", [])], [r["pin"] for r in b.get("comps", [])]
        if sorted(ca) != sorted(cb): bad.append(f"{k} comp sales differ: {len(set(ca) ^ set(cb))} not shared")
        if k != "land" and (a.get("rents") or {}).get("hud") != (b.get("rents") or {}).get("hud"): bad.append(f"{k} hud rent")
    return bad


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--archdraw", required=True); ap.add_argument("--pins", nargs="*"); ap.add_argument("--live", type=int)
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="js_comps_")
    json.dump(data.sales(), open(os.path.join(tmp, "sales.json"), "w"))
    from .config import HUD_SAFMR, HUD_SAFMR_SOURCE
    json.dump(dict(source=HUD_SAFMR_SOURCE, rents={z: {str(b): r for b, r in v.items()} for z, v in HUD_SAFMR.items()}), open(os.path.join(tmp, "hud.json"), "w"))
    exp, inputs = {}, []
    files = sorted(glob.glob(os.path.join(HUB, "comps", "*.json")))
    if a.live: files = files[::max(1, len(files) // a.live)][:a.live]      # a spread across the studied lots
    for f in files:
        c = json.load(open(f, encoding="utf-8"))
        if a.pins and c["pin"] not in a.pins: continue
        if a.live:
            C.TODAY = pd.Timestamp(c["as_of"])
            try: c = json.loads(json.dumps(C.comps(c["pin"], save=False), default=str))   # as the saved files are written
            except KeyError as e: print("skip", c["pin"], e); continue
        exp[c["pin"]] = c
        try: inputs.append(input_for(c))
        except KeyError as e: print("skip", c["pin"], e)
    json.dump(inputs, open(os.path.join(tmp, "inputs.json"), "w"))
    subprocess.run(["node", os.path.join(HERE, "js_comps_run.js"), a.archdraw, tmp], check=True)
    got = json.load(open(os.path.join(tmp, "out.json")))
    fails = {p: compare(exp[p], got.get(p, {"error": "missing"})) for p in (i["pin"] for i in inputs)}
    fails = {p: f for p, f in fails.items() if f}
    stale = [p for p in fails if exp[p].get("sales_through") != got.get(p, {}).get("sales_through")]
    print(f"{len(inputs)} lots; {len(inputs) - len(fails)} match the Python; {len(fails)} differ"
          + (f" ({len(stale)} of them valued from an older sales file: rerun hub.comps for those)" if stale else ""))
    for p, f in list(fails.items())[:20]: print(" ", p, exp[p].get("as_of"), "; ".join(f[:4]))
    json.dump(fails, open(os.path.join(tmp, "fails.json"), "w"), indent=1); print("details:", os.path.join(tmp, "fails.json"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
