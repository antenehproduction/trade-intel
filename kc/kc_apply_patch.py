"""Re-apply page add-ons to a freshly built map page: "Saved homes (Zillow)" (fav_patch.json), then "Drive for dollars" (d4d_patch.json).
Usage (cwd = kit dir): python kc/kc_apply_patch.py <built page.html> [kc/fav_patch.json]
Each patch entry inserts lines after or before an anchor line, or replaces a run of lines; anchors are matched exactly."""
import json, sys

page = sys.argv[1]
patch = json.load(open(sys.argv[2] if len(sys.argv) > 2 else "kc/fav_patch.json", encoding="utf-8"))
lines = open(page, encoding="utf-8").read().split("\n")
for p in patch:
    if "after" in p or "before" in p:
        if any(l == p["lines"][0] for l in lines): continue  # already applied
        i = lines.index(p.get("after") or p["before"]) + (1 if "after" in p else 0)
        lines[i:i] = p["lines"]
    else:
        n = len(p["replace"])
        i = next(k for k in range(len(lines)) if lines[k:k + n] == p["replace"])
        lines[i:i + n] = p["lines"]
open(page, "w", encoding="utf-8").write("\n".join(lines))
print("applied", len(patch), "patches")
