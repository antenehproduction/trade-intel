"""Package drive-for-dollars results for the map and the workbook.
  python kc/kc_d4d_publish.py <artifact dir>   (cwd = kit dir; run after kc_d4d.py)
Writes <artifact dir>/d/d4d.json (lazy-loaded by the map) and <artifact dir>/d4d/NNN.jpg thumbnails of the screenshots,
and adds a "Drive for dollars" sheet to data/kc/King_County_Trade_Intel_2017-2026.xlsx (+ data/drive_for_dollars/d4d_sites.csv).
Screenshots of Assessor pages (PIN / LEGAL entries) are never published: they show owner names (RCW 42.56.070(9))."""
import json, os, re, sys
import pandas as pd
from PIL import Image

ART = sys.argv[1]
D = json.load(open("data/drive_for_dollars/d4d_sites.json", encoding="utf-8"))
COND = {1: "Poor", 2: "Fair", 3: "Average", 4: "Good", 5: "Very good"}
NO_THUMB = {"PIN", "LEGAL"}


def pretty(a):
    """'4734 17TH AVE NE, Seattle, WA, 98105' -> ('4734 17th Ave NE', 'Seattle', '98105')"""
    parts = [p.strip() for p in a.split(",")]
    street = parts[0]
    words = []
    for w in street.split():
        u = w.upper()
        if u in ("N", "S", "E", "W", "NE", "NW", "SE", "SW"): words.append(u)
        elif re.match(r"^\d+(ST|ND|RD|TH)$", u): words.append(u[:-2] + u[-2:].lower())
        elif re.match(r"^\d", u): words.append(u)
        else: words.append(u.capitalize())
    zp = next((p for p in parts[1:] if re.match(r"^\d{5}$", p)), "")
    m = re.search(r"\s(\d{5})$", street); zp = zp or (m.group(1) if m else "")
    city = next((p for p in parts[1:] if p and p != "WA" and not re.match(r"^\d", p)), "")
    street = re.sub(r"\s+\d{5}$", "", " ".join(words))
    return street, city, zp


kinds, sites, review = {}, [], []
for l in open(os.path.join(ART, "d4d_notes.txt"), encoding="utf-8"):
    if re.match(r"^\d{3}\|", l): n, k = l.split("|")[:2]; kinds[n] = k
for s in D["sites"]:
    street, city, zp = pretty(s["addr"])
    city = city or s.get("juris", "")
    if city.upper().startswith("KING COUNTY") or not city: city = s.get("juris") or ""
    if city.upper() in ("KING COUNTY", ""): city = "Unincorporated King County"
    sites.append({"ids": s["ids"], "pin": s["pin"], "a": street, "c": city, "z": zp, "lat": s["lat"], "lng": s["lng"],
                  "ring": s.get("ring"), "st": s["status"], "cat": s["cat"], "also": s.get("also", []), "why": s["why"],
                  "jur": s.get("juris", ""), "zon": s.get("zoning", ""), "use": s.get("use", ""), "lot": s.get("lot"),
                  "yb": s.get("yb"), "sqft": s.get("sqft"), "beds": s.get("beds"), "grade": s.get("grade"),
                  "cond": COND.get(s.get("cond")), "units": s.get("units"), "land": s.get("land"), "imp": s.get("imp"),
                  "taxyr": s.get("taxyr"), "seen": [re.sub(r"\(.*?Zestimate.*?\)", "", x).strip() for x in s["seen"]]})
for r in D["review"]:
    review.append({"ids": r["ids"], "lat": r["lat"], "lng": r["lng"], "near": r["near"], "what": r["what"], "note": r["note"]})
# one review pin per spot: merge screenshots of the same marked spot
merged = {}
for r in review:
    k = (round(r["lat"], 4), round(r["lng"], 4), r["what"][:40])
    if k in merged: merged[k]["ids"] += r["ids"]
    else: merged[k] = r
review = list(merged.values())
thumbs = sorted({i for s in sites for i in s["ids"]} | {i for r in review for i in r["ids"]})
thumbs = [i for i in thumbs if kinds.get(i) not in NO_THUMB]
for s in sites + review: s["img"] = [i for i in s["ids"] if i in thumbs]
os.makedirs(os.path.join(ART, "d"), exist_ok=True); os.makedirs(os.path.join(ART, "d4d"), exist_ok=True)
json.dump({"asof": "Oct 17, 2026", "sites": sites, "review": review}, open(os.path.join(ART, "d", "d4d.json"), "w", encoding="utf-8"),
          separators=(",", ":"), allow_nan=False)
for i in thumbs:
    im = Image.open(f"data/drive_for_dollars/img/{i}.jpg").convert("RGB")
    w = 540; im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
    im.save(os.path.join(ART, "d4d", f"{i}.jpg"), quality=72, optimize=True, progressive=True)
# workbook + csv
rows = [{"Category": s["cat"], "Also fits": "; ".join(s["also"]), "Status": {"confirmed": "Confirmed address", "likely": "Likely (handwriting)"}[s["st"]],
         "Address": s["a"], "City": s["c"], "ZIP": s["z"], "PIN": s["pin"], "Why": "; ".join(s["why"]), "Zoning": s["zon"], "Present use": s["use"],
         "Lot sf": s["lot"], "Year built": s["yb"], "Living sf": s["sqft"], "Beds": s["beds"], "Grade": s["grade"], "Condition": s["cond"],
         "Units": s["units"], "Assessed land": s["land"], "Assessed improvements": s["imp"], "Tax year": s["taxyr"],
         "Screenshots": ", ".join("#" + i for i in s["ids"]), "Lat": s["lat"], "Lng": s["lng"],
         "Assessor": f"https://blue.kingcounty.com/Assessor/eRealProperty/Detail.aspx?ParcelNbr={s['pin']}"} for s in sites]
rows += [{"Category": "Needs your confirmation", "Status": "Marked on a map, no address", "Address": r["what"], "Why": r["note"],
          "Screenshots": ", ".join("#" + i for i in r["ids"]), "Lat": r["lat"], "Lng": r["lng"], "City": r["near"]} for r in review]
df = pd.DataFrame(rows)
order = {"Vacant land": 0, "Teardown / rebuild": 1, "Lot split / middle housing": 2, "Fixer / value-add": 3, "Needs your confirmation": 4}
df = df.sort_values(["Category", "City", "Address"], key=lambda c: c.map(order) if c.name == "Category" else c.fillna(""))
df.to_csv("data/drive_for_dollars/d4d_sites.csv", index=False)
xl = "data/kc/King_County_Trade_Intel_2017-2026.xlsx"
with pd.ExcelWriter(xl, engine="openpyxl", mode="a", if_sheet_exists="replace") as w:
    df.to_excel(w, sheet_name="Drive for dollars", index=False)
print("sites", len(sites), "review", len(review), "thumbs", len(thumbs),
      "json KB", os.path.getsize(os.path.join(ART, "d", "d4d.json")) // 1024,
      "thumbs MB", round(sum(os.path.getsize(os.path.join(ART, "d4d", f"{i}.jpg")) for i in thumbs) / 1e6, 1))
print(df.Category.value_counts().to_string())
