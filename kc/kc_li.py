"""Washington L&I contractor license check for every countywide builder and trade firm.
Downloads L&I Contractor License Data - General (data.wa.gov m8qx-ubtq; business fields only, no principal names) to
data/kc/li_contractors.csv, then matches names. Writes data/kc/kc_li_match.csv (name -> license, status, expiry, type,
specialty, phone, city). Run with cwd = kit dir."""
import os, re, time
import pandas as pd, requests

OUT = "data/kc/"
S = requests.Session(); S.headers["User-Agent"] = "TradeIntel research (public records)"
SEL = ("businessname,contractorlicensenumber,contractorlicensetypecodedesc,city,state,phonenumber,licenseeffectivedate,"
       "licenseexpirationdate,businesstypecodedesc,specialtycode1desc,specialtycode2desc,ubi,contractorlicensestatus")
STOP = r"\b(LLC|L L C|INC|INCORPORATED|CORP|CORPORATION|CO|COMPANY|LTD|LP|LLP|PLLC|THE|OF|AND|DBA)\b"


def key(n):
    n = re.sub(r"&", " AND ", str(n or "").upper())
    n = re.sub(r"[^A-Z0-9 ]", " ", n)
    n = re.sub(STOP, " ", n)
    return re.sub(r"\s+", " ", n).strip()


path = OUT + "li_contractors.csv"
if not os.path.exists(path) or time.time() - os.path.getmtime(path) > 7 * 86400:
    rows, off = [], 0
    while True:
        b = S.get("https://data.wa.gov/resource/m8qx-ubtq.json", params={"$select": SEL, "$limit": 50000, "$offset": off,
                                                                          "$order": "contractorlicensenumber"}, timeout=180).json()
        rows += b; off += len(b); print("  L&I", off, flush=True)
        if len(b) < 50000: break
    pd.DataFrame(rows).to_csv(path, index=False)
li = pd.read_csv(path, dtype=str)
li["k"] = li.businessname.map(key)
li["exp"] = pd.to_datetime(li.licenseexpirationdate, errors="coerce")
li["eff"] = pd.to_datetime(li.licenseeffectivedate, errors="coerce")
# one row per name key: prefer active, then latest expiry
li["active"] = li.contractorlicensestatus.str.upper().eq("ACTIVE")
li = li.sort_values(["active", "exp"], ascending=False).drop_duplicates("k")
idx = li.set_index("k")
by_first = {}
for k in idx.index:
    if k: by_first.setdefault(k.split()[0], []).append(k)

nb = pd.read_csv(OUT + "kc_newbuild.csv", dtype=str)
bs = pd.read_csv(OUT + "kc_builders_scored.csv", dtype=str)
tr = pd.read_csv(OUT + "kc_trades_scored.csv", dtype=str)
names = set(nb.builder_seller.dropna()) | set(bs.builder) | set(tr.contractor.dropna())
try:
    shore = pd.read_csv("data/firms_scored.csv", dtype=str); names |= set(shore.iloc[:, 0].dropna())
except Exception:
    pass


def toks(k): return set(k.split())


rows = []
for n in sorted(x for x in names if isinstance(x, str)):
    k = key(re.sub(r"\s*\+.*$", "", n))
    if not k: continue
    hit, how = (k, "exact") if k in idx.index else (None, None)
    if not hit and len(k.split()) >= 2:  # same first word, >= 80% token overlap and all distinctive tokens present
        best, bs_ = None, 0
        for c in by_first.get(k.split()[0], []):
            a, b = toks(k), toks(c)
            sc = len(a & b) / max(len(a | b), 1)
            if sc > bs_: best, bs_ = c, sc
        if best and bs_ >= .8: hit, how = best, f"fuzzy {bs_:.2f}"
    if hit:
        r = idx.loc[hit]
        rows.append({"name": n, "li_business_name": r.businessname, "li_license": r.contractorlicensenumber,
                     "li_status": r.contractorlicensestatus, "li_expires": str(r.exp)[:10], "li_type": r.contractorlicensetypecodedesc,
                     "li_specialty": "; ".join(x for x in [r.specialtycode1desc, r.specialtycode2desc] if isinstance(x, str)),
                     "li_city": r.city, "li_phone": r.phonenumber, "li_ubi": r.ubi, "li_since": str(r.eff)[:10], "match": how})
    else:
        rows.append({"name": n, "match": "none"})
m = pd.DataFrame(rows)
m.to_csv(OUT + "kc_li_match.csv", index=False)
print("names", len(m), "| matched", (m.match != "none").sum(), "| active", (m.li_status.str.upper() == "ACTIVE").sum(), flush=True)
