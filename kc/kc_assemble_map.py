"""Build the King County map page: Shoreline detail (from assemble_map inputs) + countywide graded projects.
Usage (cwd = kit dir): python kc/kc_assemble_map.py <scratchpad dir> <leaflet.css path>
Reads data/kc/kc_projects.csv, kc_firms_graded.csv, kc_geo.json, kc_base.json and the Shoreline map data."""
import ast, json, math, re, sys
import pandas as pd

sp, lcss = sys.argv[1], sys.argv[2]
K = "data/kc/"
esc = lambda s: s.replace("</", "<\\/")
pr = pd.read_csv(K + "kc_projects.csv", dtype={"permit": str})
pr["pins"] = pr.pins.map(ast.literal_eval)
firms = pd.read_csv(K + "kc_firms_graded.csv")
bl = firms[firms.role == "Builder / developer"].set_index("firm")
geo = json.load(open(K + "kc_geo.json"))

b_names = sorted(set(pr.builder.dropna()))
b_idx = {n: i for i, n in enumerate(b_names)}
num = lambda v, f=float: None if pd.isna(v) else f(v)
B = []
for n in b_names:
    r = bl.loc[n] if n in bl.index else None
    if r is None:
        B.append([n, "", None, 0, 0, "", "", "", "", None, ""]); continue
    B.append([n, r.grade if isinstance(r.grade, str) else "", num(r.score, int), int(r.projects), int(r.homes), r.jurisdictions,
              r.license if isinstance(r.license, str) else "", r.license_status if isinstance(r.license_status, str) else "",
              r.license_expires if isinstance(r.license_expires, str) else "", num(r.median_psf, int),
              r.metrics_used if isinstance(r.metrics_used, str) else ""])

shore = pr[pr.jurisdiction == "Shoreline"]
sb = {pin: b_idx[b] for pins, b in zip(shore.pins, shore.builder) if isinstance(b, str) for pin in pins}
kc = pr[(pr.jurisdiction != "Shoreline") & pr.lat.notna()].reset_index(drop=True)

J = sorted(kc.jurisdiction.unique()); Ji = {j: i for i, j in enumerate(J)}
CATS = ["NEW SFR", "TOWNHOUSE", "ADU", "DADU", "SMALL MULTIFAMILY"]; Ci = {c: i for i, c in enumerate(CATS)}
PH = ["Under construction", "Selling", "Completed", "Completed & sold"]; Pi = {p: i for i, p in enumerate(PH)}
TER = ["Flat", "Gentle slope", "Moderate slope", "Steep (hillside)", "Very steep"]; Ti = {t: i for i, t in enumerate(TER)}
Z = sorted(set(kc.zoning.dropna().astype(str).str.strip()) - {""}); Zi = {z: i for i, z in enumerate(Z)}
ctrs = sorted(set(kc.contractor.dropna()) - {""}); Ci2 = {c: i for i, c in enumerate(ctrs)}
iv = lambda v: -1 if pd.isna(v) else int(v)
rows, lots = [], []
for i, r in kc.iterrows():
    z = str(r.zoning).strip() if isinstance(r.zoning, str) else ""
    rows.append([round(r.lng * 1e5), round(r.lat * 1e5), Ji[r.jurisdiction], Ci.get(r["cat"], 0), Pi.get(r.phase, 2), int(r.homes),
                 iv(r.units), iv(r.yr_built), iv(r.sqft), iv(r.lot_sqft), -1 if pd.isna(r.slope) else round(r.slope * 10),
                 Ti.get(r.terrain, -1), Zi.get(z, -1), b_idx.get(r.builder, -1), int(r.sold), -1 if pd.isna(r.median_price) else round(r.median_price / 1000),
                 None if pd.isna(r.median_psf) else int(r.median_psf), str(r.last_sale)[:7] if isinstance(r.last_sale, str) else "",
                 r.permit if isinstance(r.permit, str) else "", r.address.strip() if isinstance(r.address, str) else "",
                 str(r.permit_issued)[:10] if isinstance(r.permit_issued, str) else "", None if pd.isna(r.review_cycles) else int(r.review_cycles),
                 None if pd.isna(r.speed_to_issue) else int(r.speed_to_issue), Ci2.get(r.contractor, -1) if isinstance(r.contractor, str) else -1,
                 r.trades if isinstance(r.trades, str) else "", " ".join(r.pins)])
    for p in r.pins:
        g = geo.get(p)
        if g and g.get("r"): lots.append({"a": [i], "r": [g["r"]]})
KCD = {"j": J, "cats": CATS, "ph": PH, "ter": TER, "z": Z, "b": B, "c": ctrs, "r": rows, "sb": sb}
print("county rows", len(rows), "| lots", len(lots), "| builders", len(B), "| zones", len(Z), "| jurisdictions", len(J))

t = open(f"{sp}/kc_map_template.html", encoding="utf-8").read()
css = re.sub(r"url\([^)]*\)", "none", open(lcss, encoding="utf-8").read())
P = json.load(open("data/map_projects.json"))
out = (t.replace("/*__LEAFLET_CSS__*/", css).replace("/*__PROJECTS__*/[]", esc(json.dumps(P, separators=(",", ":"))))
        .replace("/*__BASE__*/{}", esc(open("data/map_base.json").read()))
        .replace("/*__KC__*/{}", esc(json.dumps(KCD, separators=(",", ":"), allow_nan=False))))
env = json.load(open("data/site_env.json"))
trees = {p["pin"]: [[round(x, 6), round(y, 6), h] for x, y, h in env.get(p["pin"], {}).get("trees", [])] for p in P if env.get(p["pin"], {}).get("trees")}
blobs = {f"ly-{n}": open(f"data/layers/{n}.json").read() for n in ["zoning", "parcels", "buildings", "easements"]}
blobs["ly-trees"] = json.dumps(trees, separators=(",", ":"))
blobs["ly-slope"] = open("data/slope_hazards.json").read()
blobs["ly-kclots"] = json.dumps({"fields": ["row"], "f": lots}, separators=(",", ":"))
blobs["ly-kcbase"] = open(K + "kc_base.json").read()
import base64


def pack(vals):
    b = bytearray()
    for v in vals:
        u = (v << 1) ^ (v >> 63)
        while True:
            t = u & 0x7F; u >>= 7
            if u: b.append(t | 0x80)
            else: b.append(t); break
    return base64.b64encode(bytes(b)).decode()


def pack_layer(txt):
    j = json.loads(txt)
    for f in j["f"]: f["r"] = [pack(r) for r in f["r"]]
    return json.dumps(j, separators=(",", ":"))


for n in ["zoning", "parcels", "buildings", "easements", "kclots"]:
    blobs[f"ly-{n}"] = pack_layer(blobs[f"ly-{n}"])
kb = json.loads(blobs["ly-kcbase"])
for c in kb["cities"]: c["r"] = [pack(r) for r in c["r"]]
for k in ("fwy", "art", "lakes"): kb[k] = [pack(r) for r in kb[k]]
blobs["ly-kcbase"] = json.dumps(kb, separators=(",", ":"))
sl = json.loads(blobs["ly-slope"])
for z in sl: z["d"] = pack(z["d"])
blobs["ly-slope"] = json.dumps(sl, separators=(",", ":"))
for k, v in blobs.items(): print(f"  {k}: {len(v)/1048576:.2f} MB")
print("  KC rows blob:", round(len(json.dumps(KCD, separators=(',', ':'))) / 1048576, 2), "MB")
out += "".join(f'\n<script type="application/json" id="{k}">{esc(v)}</script>' for k, v in blobs.items())
open(f"{sp}/shoreline-build-map.html", "w", encoding="utf-8").write(out)
print("page", round(len(out.encode()) / 1048576, 2), "MB")
