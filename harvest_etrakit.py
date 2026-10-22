"""Harvest permits from a TRAKiT/eTRAKiT public portal (built for Shoreline, WA).

Usage:
  python harvest_etrakit.py --prefix TWN MFR SFR --out data/permits.csv
  python harvest_etrakit.py --parcels data/project_parcels.txt --out data/trade_permits.csv

Notes learned the hard way (see README):
  * Search results are capped at 100 rows (10 pages). Split a prefix ("SFR19")
    into sub-prefixes ("SFR19-0".."SFR19-9", then "SFR19-01"...) when the cap is hit.
  * After a new search the grid keeps the previous page index: click "First" first.
  * Changing the "Search By" dropdown triggers a full postback (page reload).
  * Detail pages are plain GETs: /Search/permit.aspx?activityNo=<PERMIT>.
"""
import argparse, csv, re, time, os, yaml
from datetime import datetime
import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

CFG = yaml.safe_load(open(os.path.join(os.path.dirname(__file__), "config.yaml")))
BASE = CFG["etrakit_base"]
SLEEP = CFG.get("rate_limit_seconds", 1.0)
COLS = ["permit", "applied", "issued", "type", "parcel", "address", "owner", "applicant", "contractor"]


def _pager(page):
    txt = page.locator("span.font12").filter(has_text=re.compile(r"page \d+ of \d+", re.I))
    if txt.count() == 0:
        return None
    m = re.search(r"page\s+(\d+)\s+of\s+(\d+)", txt.first.inner_text(), re.I)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _rows(page):
    out = []
    for tr in page.locator("tr.rgRow, tr.rgAltRow").all():
        cells = [c.inner_text().strip() for c in tr.locator("td").all()]
        if len(cells) >= 9:
            out.append(dict(zip(COLS, cells[:9])))
    return out


def _wait_page(page, target, tries=40):
    for _ in range(tries):
        p = _pager(page)
        if p and p[0] == target:
            time.sleep(0.4)
            return True
        time.sleep(0.35)
    return False


def set_search_by(page, field):
    sel = page.locator("#cplMain_ddSearchBy")
    if sel.input_value() != field:
        with page.expect_navigation():
            sel.select_option(field)  # full postback
        time.sleep(0.8)


def search(page, value, op="BEGINS WITH", match=lambda r: True):
    page.locator("#cplMain_ddSearchOper").select_option(op)
    page.locator("#cplMain_txtSearchString").fill(value)
    page.locator("#ctl00_cplMain_btnSearch").click()
    for _ in range(40):
        time.sleep(0.4)
        r = _rows(page)
        if r and all(match(x) for x in r):
            break
    else:
        return [], 0
    p = _pager(page)
    if p and p[0] != 1:
        page.locator("input[id$=btnPageFirst]").click()
        _wait_page(page, 1)
    seen = {}
    while True:
        for r in _rows(page):
            if match(r):
                seen[r["permit"]] = r
        p = _pager(page)
        if not p or p[0] >= p[1]:
            break
        page.locator("input[id$=btnPageNext]").click()
        if not _wait_page(page, p[0] + 1):
            break
        time.sleep(SLEEP)
    return list(seen.values()), (p[1] if p else 1)


def harvest_prefix(page, prefix):
    rows, pages = search(page, prefix, match=lambda r: r["permit"].startswith(prefix))
    if pages >= 10 and len(rows) >= 100:  # capped -> split
        sep = "" if "-" in prefix else "-"
        out = []
        for d in "0123456789":
            out += harvest_prefix(page, prefix + sep + d)
        return out
    return rows


LABELS = ["Type", "Subtype", "Short Description", "Status", "Applied Date", "Approved Date",
          "Issued Date", "Finaled Date", "Expiration Date", "Linked Activities"]


def parse_detail(html):
    soup = BeautifulSoup(html, "html.parser")
    pi = soup.find(id="cplMain_RadPageViewPermitInfo")
    t = re.sub(r"\s+", " ", pi.get_text(" ")) if pi else ""

    def g(label):
        nxt = "|".join(re.escape(l) + ":?" for l in LABELS if l != label)
        m = re.search(re.escape(label) + r":\s*(.*?)\s*(?:" + nxt + r"|$)", t)
        return m.group(1).strip() if m else ""

    def table(pid):
        el = soup.find(id=pid)
        if not el:
            return []
        rows = [[td.get_text(strip=True) for td in tr.find_all("td")] for tr in el.find_all("tr")]
        return [r for r in rows if len(r) >= 4]

    reviews = [r for r in table("cplMain_RadPageViewReviews") if r[0] != "Type"]
    insps = [r for r in table("cplMain_RadPageViewInspections") if re.search(r"\d/\d", " ".join(r))]
    return {
        "subtype": g("Subtype"), "description": g("Short Description"), "status": g("Status"),
        "approved": g("Approved Date"), "finaled": g("Finaled Date"), "expires": g("Expiration Date"),
        "reviews": len(reviews),
        "resubmittals": sum(1 for r in reviews if re.search(r"RESUBMITTAL REQUIRED|CORRECTION|DENIED|DISAPPROVED", r[2], re.I)),
        "review_detail": ";".join(f"{r[0]}|{r[2]}" for r in reviews),
        "inspections": len(insps),
        "insp_pass": sum(1 for r in insps if re.match(r"PASSED", r[2], re.I)),
        "insp_fail": sum(1 for r in insps if re.search(r"FAIL|NOT READY|REINSPECT", r[2], re.I)),
        "insp_partial": sum(1 for r in insps if re.search(r"PARTIAL", r[2], re.I)),
    }


def fetch_details(context, permits):
    s = requests.Session()
    for c in context.cookies():
        s.cookies.set(c["name"], c["value"], domain=c["domain"])
    s.headers["User-Agent"] = "TradeIntel research (public records)"
    for i, r in enumerate(permits):
        try:
            h = s.get(f"{BASE}/Search/permit.aspx", params={"activityNo": r["permit"]}, timeout=30).text
            r.update(parse_detail(h))
        except Exception as e:  # keep going; log
            r["detail_error"] = str(e)
        time.sleep(SLEEP)
        if i % 50 == 0:
            print(f"  details {i}/{len(permits)}")
    return permits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefix", nargs="*", default=[])
    ap.add_argument("--parcels", help="file with one APN per line (trade harvest)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--headed", action="store_true")
    a = ap.parse_args()
    y0, y1 = CFG["years"]
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=not a.headed)
        ctx = b.new_context()
        page = ctx.new_page()
        page.goto(f"{BASE}/Search/permit.aspx")
        out = []
        if a.prefix:
            set_search_by(page, "Permit_Main.PERMIT_NO")
            for pre in a.prefix:
                for y in range(y0 % 100, y1 % 100 + 1):
                    rows = harvest_prefix(page, f"{pre}{y:02d}")
                    print(f"{pre}{y:02d}: {len(rows)}")
                    out += rows
        if a.parcels:
            set_search_by(page, "Permit_Main.SITE_APN")
            for apn in [l.strip() for l in open(a.parcels) if l.strip()]:
                rows, _ = search(page, apn, op="EQUALS", match=lambda r, apn=apn: r["parcel"] == apn)
                out += rows
                time.sleep(SLEEP)
        out = fetch_details(ctx, out)
        b.close()
    keys = sorted({k for r in out for k in r}, key=lambda k: (k not in COLS, k))
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(out)
    print(f"wrote {len(out)} rows -> {a.out} at {datetime.now():%Y-%m-%d %H:%M}")


if __name__ == "__main__":
    main()
