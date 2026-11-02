"""Screen every lot on the target list that qualifies, before anyone calls an owner (SOP 1 on the whole list).

  python -m hub.batch_screen                         (Qualifies at market + Qualifies at <=15% off)
  python -m hub.batch_screen --tiers all             (every tier except Fails)
  python -m hub.batch_screen --new 25                (only qualifying lots with no screen card yet, best first, at most 25: the weekly refresh)
Runs 4 lots at a time (each lot is about 30 polite map queries, cached 90 days), then writes
data/hub/screens/batch-<date>.csv and .md: the call for each lot and why, with the target-list numbers beside it.
"""
import argparse, csv, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed

from .config import DATA, HUB
from .screen import screen, target_row

TIERS = {"Qualifies at market", "Qualifies at ≤15% off"}


def run(tiers, workers=4, new=None):
    rows = json.load(open(os.path.join(DATA, "kc", "target", "targets.json"), encoding="utf-8"))["rows"]
    todo = [r for r in rows if r["tier"] in tiers] if tiers else [r for r in rows if r["tier"] != "Fails"]
    if new is not None:     # lots new to these tiers: no screen card yet, the best max offer against price first
        have = {f[:10] for f in os.listdir(os.path.join(HUB, "screens")) if f.endswith(".json") and f[:10].isdigit()}
        todo = sorted((r for r in todo if r["pin"] not in have), key=lambda r: -(r.get("mao") or 0) / max(r.get("price") or 1, 1))[:new]
    if not todo:
        print("screening 0 lots: every one already has a screen card", flush=True); return []
    print(f"screening {len(todo)} lots", flush=True)
    target_row(todo[0]["pin"])   # load the shared tables once, before the threads start
    out, t0 = [], time.time()
    with ThreadPoolExecutor(workers) as ex:
        jobs = {ex.submit(screen, r["pin"]): r for r in todo}
        for i, j in enumerate(as_completed(jobs), 1):
            r = jobs[j]
            try:
                s = j.result()
                stops = [c for c in s["checks"] if c["status"] == "stop"]; flags = [c for c in s["checks"] if c["status"] == "flag"]
                out.append(dict(pin=r["pin"], addr=r["addr"], zip=r["zip"], tier=r["tier"], plan=r["plan_label"], likely=r["price"], max_offer_70=r["mao"],
                                call=s["call"], why=s["why"], zone=s["zone"], homes=s["rules"]["homes"],
                                stops="; ".join(f"{c['check']}: {c['detail']}" for c in stops), flags="; ".join(c["check"] for c in flags)))
            except Exception as e:
                out.append(dict(pin=r["pin"], addr=r["addr"], zip=r["zip"], tier=r["tier"], call="Error", why=str(e)[:120]))
            if i % 10 == 0 or i == len(todo): print(f"  {i}/{len(todo)} done ({time.time() - t0:.0f}s)", flush=True)
    order = {"Pursue": 0, "Pursue with terms": 1, "Watch": 2, "Study": 3, "Reject": 4, "Error": 5}
    out.sort(key=lambda x: (order.get(x["call"], 9), -(x.get("max_offer_70") or 0) / max(x.get("likely") or 1, 1)))
    stamp = time.strftime("%Y-%m-%d") + ("-new" if new is not None else "")
    d = os.path.join(HUB, "screens")
    with open(os.path.join(d, f"batch-{stamp}.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["pin", "addr", "zip", "tier", "plan", "likely", "max_offer_70", "call", "why", "zone", "homes", "stops", "flags"], extrasaction="ignore")
        w.writeheader(); w.writerows(out)
    open(os.path.join(d, f"batch-{stamp}.md"), "w", encoding="utf-8").write(markdown(out, stamp))
    return out


def markdown(out, stamp):
    m = lambda v: f"${v:,.0f}" if isinstance(v, (int, float)) and v else ""
    calls = {}
    for r in out: calls[r["call"]] = calls.get(r["call"], 0) + 1
    reasons = {}
    for r in out:
        for s in filter(None, (r.get("stops") or "").split("; ")): reasons[s.split(":")[0]] = reasons.get(s.split(":")[0], 0) + 1
    L = [f"# Target list screen · {stamp}", "", f"{len(out)} lots screened: " + ", ".join(f"{k} {v}" for k, v in calls.items()) + ".", ""]
    if reasons: L += ["Rejected for: " + ", ".join(f"{k} ({v})" for k, v in sorted(reasons.items(), key=lambda x: -x[1])) + ".", ""]
    L += ["| Call | Address | ZIP | List tier | Likely price | 70% max offer | Plan | Why | Flags |", "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    L += [f"| {r['call']} | {r['addr']} | {r['zip']} | {r['tier']} | {m(r.get('likely'))} | {m(r.get('max_offer_70'))} | {r.get('plan', '')} | "
          f"{r.get('stops') or r.get('why', '')} | {r.get('flags', '')} |" for r in out]
    return "\n".join(L)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--tiers", default="qualifies"); ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--new", type=int, help="screen only lots with no screen card yet, at most this many")
    a = ap.parse_args()
    out = run(None if a.tiers == "all" else TIERS, a.workers, a.new)
    if out: print(markdown(out, time.strftime("%Y-%m-%d")).split("\n| Call")[0])
