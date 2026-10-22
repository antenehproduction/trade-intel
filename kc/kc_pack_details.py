"""Compact data/kc/details/*.json for publishing: repeated words become indexes into one shared table (d/dict.json),
buildings become fixed-order arrays. Output: data/kc/details_packed/ (page reads d/<cell>.json, d/dict.json, d/comps.json).
Record layout (all keys optional):
  j,z,use,type,hbu[2],views{name:rating},site{label:value}  -> strings replaced by dict indexes (numbers stay numbers)
  b: [[BCOLS...]]  s: [[date, price, instr, reason, proptype, sellerIsCompany, buyerIsCompany]]
  p: [[permit, type, issued, value, status, description]]  av: [billYr, land, imps, taxableLand, taxableImps, taxStatus, newConstr]"""
import json, os, shutil

SRC, OUT = "data/kc/details/", "data/kc/details_packed/"
shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
BCOLS = ["no", "addr", "units", "stories", "grade", "cond", "sqft", "f1", "fh", "f2", "fu", "bsmt", "fbsmt", "gar_att", "gar_bsmt",
         "porch_open", "porch_encl", "deck", "heat", "fuel", "beds", "bf", "b34", "bh", "fp", "yb", "yr", "daylight", "brick", "complete"]
WORDS = {}


import math


def clean(o):
    """JSON has no NaN: missing numbers/strings become null."""
    if isinstance(o, float) and math.isnan(o): return None
    if isinstance(o, list): return [clean(x) for x in o]
    if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
    return o


def w(s):
    if not isinstance(s, str) or s == "": return s
    if s not in WORDS: WORDS[s] = len(WORDS)
    return WORDS[s]


for f in sorted(os.listdir(SRC)):
    if f == "comps.json":
        json.dump(clean(json.load(open(SRC + f))), open(OUT + f, "w"), separators=(",", ":"), allow_nan=False); continue
    d = json.load(open(SRC + f)); out = {}
    for pin, r in d.items():
        q = {}
        for k in ("j", "z", "use", "type", "str", "levy"):
            if r.get(k): q[k] = w(r[k]) if k in ("j", "use", "type", "z") else r[k]
        if r.get("lot"): q["lot"] = r["lot"]
        if r.get("plat"): q["plat"] = r["plat"]
        if any(r.get("hbu", [])): q["hbu"] = [w(x) for x in r["hbu"]]
        if r.get("views"): q["v"] = [[w(k), w(v)] for k, v in r["views"].items()]
        if r.get("site"): q["si"] = [[w(k), w(v)] for k, v in r["site"].items()]
        if r.get("b"):
            q["b"] = [[w(b.get(c)) if c in ("grade", "cond", "heat", "fuel") else (1 if b.get(c) is True else 0 if b.get(c) is False else b.get(c))
                       for c in BCOLS] for b in r["b"]]
        if r.get("s"): q["s"] = [[x[0], x[1], w(x[2]), w(x[3]), w(x[4]), x[5], x[6]] for x in r["s"]]
        if r.get("p"): q["p"] = [[x[0], w(x[1]), x[2], x[3], w(x[4]), x[5]] for x in r["p"]]
        if r.get("av"):
            a = r["av"]; q["av"] = [a["yr"], a["land"], a["imps"], a["tland"], a["timps"], a["stat"], 1 if a["newc"] else 0]
        if r.get("val"): q["val"] = r["val"]
        out[pin] = q
    json.dump(clean(out), open(OUT + f, "w"), separators=(",", ":"), allow_nan=False)
json.dump({"words": list(WORDS), "bcols": BCOLS}, open(OUT + "dict.json", "w"), separators=(",", ":"))
sizes = sorted(os.path.getsize(OUT + f) for f in os.listdir(OUT))
print("files", len(sizes), "| total MB", round(sum(sizes) / 1048576, 1), "| largest MB", round(sizes[-1] / 1048576, 2), "| words", len(WORDS))
