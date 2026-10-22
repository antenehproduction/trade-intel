"""Enrich firms with WA L&I contractor registration data (data.wa.gov, Socrata SODA).

Datasets (public, no key needed; add an app token for higher rate limits):
  m8qx-ubtq  General: business name, license #, type, status, phone, address, specialty, UBI, principal
  4xk5-x9j6  Principals (owners)
  bzff-4fmt  Bonds
  ciwg-agsx  Insurance
Usage: python enrich_li.py --firms data/firms.csv --out data/firms_li.csv
"""
import argparse, time, re
import pandas as pd, requests

GEN = "https://data.wa.gov/resource/m8qx-ubtq.json"
SUFFIX = re.compile(r"\b(LLC|INC|CORP|CO|PLLC|LTD|THE|COMPANY)\b|[.,']")


def norm(s):
    return re.sub(r"\s+", " ", SUFFIX.sub("", str(s).upper())).strip()


def lookup(name, session):
    q = norm(name).replace("'", "''")
    if len(q) < 3:
        return None
    r = session.get(GEN, params={
        "$where": f"upper(businessname) like '%{q}%'",
        "$order": "licenseexpirationdate DESC", "$limit": 5}, timeout=30)
    rows = r.json() if r.ok else []
    if not rows:
        return None
    best = sorted(rows, key=lambda x: (norm(x.get("businessname")) != q, x.get("contractorlicensestatus") != "ACTIVE"))[0]
    return {
        "li_business_name": best.get("businessname"), "li_license": best.get("contractorlicensenumber"),
        "li_type": best.get("contractorlicensetypecodedesc"), "li_status": best.get("contractorlicensestatus"),
        "li_expires": (best.get("licenseexpirationdate") or "")[:10], "li_phone": best.get("phonenumber"),
        "li_address": " ".join(filter(None, [best.get("address1"), best.get("city"), best.get("state"), best.get("zip")])),
        "li_specialty": best.get("specialtycode1desc"), "li_principal": best.get("primaryprincipalname"),
        "li_ubi": best.get("ubi"), "li_matches": len(rows),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--firms", required=True, help="CSV with a 'firm' column")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    df = pd.read_csv(a.firms)
    s = requests.Session()
    s.headers["User-Agent"] = "TradeIntel research (public records)"
    recs = []
    for f in df["firm"]:
        recs.append(lookup(f, s) or {})
        time.sleep(0.3)
    pd.concat([df, pd.DataFrame(recs)], axis=1).to_csv(a.out, index=False)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
