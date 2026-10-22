"""City permit adapters for jurisdictions that publish open permit data with contractor names.
Writes a common schema so every city plugs into the same scoring:
  data/kc/city_projects.csv  ground-up residential permits (1-9 units, ADU/DADU included), one row per permit
  data/kc/city_trades.csv    trade permits (electrical, mechanical, plumbing, side sewer, fire sprinkler) at those sites
Adapters: seattle (Socrata), bellevue (ArcGIS). Shoreline stays on harvest_safe.py (eTRAKiT) and is merged by kc_build.py.
Run with cwd = kit dir. Usage: python kc_cities.py [seattle] [bellevue]"""
import json, os, re, sys, time
import pandas as pd, requests

OUT = "data/kc/"
os.makedirs(OUT, exist_ok=True)
S = requests.Session(); S.headers["User-Agent"] = "TradeIntel research (public records)"
SINCE = "2017-01-01"
COLS = ["jurisdiction", "permit", "kind", "address", "pin", "applied", "issued", "finaled", "status", "units", "value",
        "contractor", "applicant", "owner_entity", "description", "zoning", "review_days", "review_cycles", "lat", "lng", "link"]


def get(url, params, tries=5):
    for i in range(tries):
        try:
            r = (S.post(url, data=params, timeout=180) if "arcgis" in url else S.get(url, params=params, timeout=180))
            r.raise_for_status(); return r.json()
        except Exception as ex:
            if i == tries - 1: raise
            time.sleep(4 * (i + 1))


def norm_addr(a):
    a = re.sub(r"\s+", " ", str(a or "").upper()).strip()
    a = re.sub(r"\b(UNIT|APT|#)\s*\S+$", "", a).strip()
    return a


def entity_only(n):
    n = str(n or "").strip()
    return n if re.search(r"\b(LLC|INC|CORP|CO|LP|LTD|HOMES?|BUILDERS?|CONSTRUCTION|DEVELOPMENT|INVESTMENTS?|PROPERTIES|GROUP|PARTNERS|TRUST)\b", n.upper()) else ""


# ---------------- Seattle ----------------
SEA = "https://data.seattle.gov/resource/"


def socrata_all(ds, where, select, order="permitnum"):
    rows, off = [], 0
    while True:
        b = get(SEA + ds + ".json", {"$where": where, "$select": select, "$order": order, "$limit": 50000, "$offset": off})
        rows += b; off += len(b)
        print(f"  {ds}: {off}", flush=True)
        if len(b) < 50000: return pd.DataFrame(rows)
        time.sleep(1)


SEA_TRADES = {"Single-Family/Duplex Furnace": "mechanical", "Mechanical": "mechanical", "Refrigeration": "mechanical",
              "Fire Sprinkler and Suppression": "fire_sprinkler", "Boiler/Pressure Vessel": "mechanical", "Conveyance": "elevator"}
SUFFIX = re.compile(r"^(.*?\b(?:INC|LLC|L L C|CO|CORP|CORPORATION|COMPANY|LTD|LP|LLP|PLLC))\b\.?", re.I)


def clean_contractor(n):
    """Keep the business name; drop a principal's personal name some cities append after the entity suffix.
    Names with no entity suffix are kept as filed (sole proprietors register under their own name)."""
    n = re.sub(r"\s+", " ", str(n or "")).strip(" ,")
    if n.upper() in ("OWNER", "OWNER BUILDER", "HOMEOWNER", "NONE", "N/A"):
        return ""
    m = SUFFIX.match(n)
    return m.group(1).strip() if m else n


def seattle():
    w = (f"applieddate >= '{SINCE}' AND permittypemapped = 'Building' AND permitclass in ('Single Family/Duplex','Multifamily') "
         "AND housingunitsadded >= 1 AND housingunitsadded <= 9")
    sel = ("permitnum,permitclass,permittypedesc,description,housingunitsadded,estprojectcost,applieddate,issueddate,completeddate,"
           "statuscurrent,originaladdress1,contractorcompanyname,latitude,longitude,totaldaysplanreview,numberreviewcycles,zoning,"
           "dwellingunittype,link,development_site")
    b = socrata_all("76t5-zqzr", w, sel)
    b = b[~b.description.str.contains(r"\b(alter|remodel|repair|change of use)\b", case=False, na=False) |
          b.dwellingunittype.str.contains("Accessory", na=False)]
    p = pd.DataFrame({"jurisdiction": "Seattle", "permit": b.permitnum,
                      "kind": b.dwellingunittype.fillna(b.permitclass), "address": b.originaladdress1.map(norm_addr), "pin": "",
                      "applied": b.applieddate.str[:10], "issued": b.issueddate.str[:10], "finaled": b.completeddate.str[:10],
                      "status": b.statuscurrent, "units": pd.to_numeric(b.housingunitsadded), "value": pd.to_numeric(b.estprojectcost),
                      "contractor": b.contractorcompanyname.fillna("").map(clean_contractor), "applicant": "", "owner_entity": "",
                      "description": b.description.str[:300], "zoning": b.zoning, "review_days": pd.to_numeric(b.totaldaysplanreview),
                      "review_cycles": pd.to_numeric(b.numberreviewcycles), "lat": pd.to_numeric(b.latitude),
                      "lng": pd.to_numeric(b.longitude), "link": b.link.map(lambda d: d.get("url") if isinstance(d, dict) else "")})
    addrs = set(p.address)
    trades = []
    for ds, kind in [("c87v-5hwh", None), ("c4tj-daue", "electrical")]:
        t = socrata_all(ds, f"applieddate >= '{SINCE}' AND permitclass in ('Single Family/Duplex','Multifamily')",
                        ("permitnum," + ("" if kind else "permittype,") + "description,applieddate,issueddate,completeddate,statuscurrent,originaladdress1,contractorcompanyname"))
        t["address"] = t.originaladdress1.map(norm_addr)
        t = t[t.address.isin(addrs)]
        trades.append(pd.DataFrame({"jurisdiction": "Seattle", "permit": t.permitnum,
                                    "trade": kind or t.permittype.map(SEA_TRADES).fillna("other"), "address": t.address,
                                    "applied": t.applieddate.str[:10], "issued": t.issueddate.str[:10],
                                    "finaled": t.completeddate.str[:10], "status": t.statuscurrent,
                                    "contractor": t.contractorcompanyname.fillna("").map(clean_contractor), "description": t.description.str[:200]}))
    return p, pd.concat(trades)


# ---------------- Bellevue ----------------
BEL = "https://services1.arcgis.com/EYzEZbDhXZjURPbP/arcgis/rest/services/Bellevue_Permit/FeatureServer/0/query"
BEL_TRADES = {"Electrical No Plan Review": "electrical", "Electrical Plan Review": "electrical", "Mechanical No Plan Review": "mechanical",
              "Mechanical Plan Review": "mechanical", "Plumbing No Plan Review": "plumbing", "Plumbing Plan Review": "plumbing",
              "Side Sewer Connection": "side_sewer", "Single Family Fire Sprinklers": "fire_sprinkler",
              "Fire Sprinklers No Plan Review": "fire_sprinkler", "Water Service": "water_service", "ROW Single Family": "right_of_way"}
ms = lambda v: pd.to_datetime(v, unit="ms", errors="coerce").dt.strftime("%Y-%m-%d")


def arcgis_all(where, fields):
    rows, off = [], 0
    while True:
        j = get(BEL, {"where": where, "outFields": fields, "returnGeometry": "true", "outSR": 4326, "resultOffset": off,
                      "resultRecordCount": 2000, "orderByFields": "ObjectId", "f": "json"})
        fs = j.get("features", [])
        for f in fs:
            a = f["attributes"]; g = f.get("geometry") or {}
            a["lng"], a["lat"] = g.get("x"), g.get("y"); rows.append(a)
        off += len(fs)
        if len(fs) < 2000 and not j.get("exceededTransferLimit"): break
    return pd.DataFrame(rows)


def bellevue():
    f = "PERMITNUMBER,PERMITTYPEDESCRIPTION,SITEADDRESS,PERMITSTATUS,PARCELNUMBER,PROJECTDESCRIPTION,APPLIEDDATE,ISSUEDDATE,FINALEDDATE,APPLICANT,OWNER,CONTRACTOR,DWELLINGUNITSCREATED,VALUATION,ZONING,MBPSTATUSSITE"
    b = arcgis_all("PERMITYEAR >= 2017 AND (PERMITTYPEDESCRIPTION LIKE 'Single Family New%' OR PERMITTYPEDESCRIPTION LIKE 'Middle Housing New%' "
                   "OR (DWELLINGUNITSCREATED BETWEEN 1 AND 9 AND FOLDERGROUP = 'Building'))", f)
    print("  bellevue projects", len(b), flush=True)
    p = pd.DataFrame({"jurisdiction": "Bellevue", "permit": b.PERMITNUMBER, "kind": b.PERMITTYPEDESCRIPTION.str.strip(),
                      "address": b.SITEADDRESS.map(norm_addr), "pin": b.PARCELNUMBER, "applied": ms(b.APPLIEDDATE),
                      "issued": ms(b.ISSUEDDATE), "finaled": ms(b.FINALEDDATE), "status": b.PERMITSTATUS,
                      "units": b.DWELLINGUNITSCREATED, "value": b.VALUATION,
                      "contractor": b.CONTRACTOR.fillna("").map(clean_contractor).replace({"OWNER": ""}),
                      "applicant": b.APPLICANT.map(entity_only), "owner_entity": b.OWNER.map(entity_only),
                      "description": b.PROJECTDESCRIPTION.str[:300], "zoning": b.ZONING, "review_days": None, "review_cycles": None,
                      "lat": b.lat, "lng": b.lng, "link": b.MBPSTATUSSITE})
    pins = sorted(set(p.pin.dropna()))
    tr = []
    for i in range(0, len(pins), 150):
        chunk = ",".join(f"'{x}'" for x in pins[i:i + 150])
        t = arcgis_all(f"PERMITYEAR >= 2017 AND PARCELNUMBER IN ({chunk})",
                       "PERMITNUMBER,PERMITTYPEDESCRIPTION,SITEADDRESS,PARCELNUMBER,APPLIEDDATE,ISSUEDDATE,FINALEDDATE,PERMITSTATUS,CONTRACTOR,PROJECTDESCRIPTION")
        if len(t): tr.append(t)
        print(f"  bellevue trades {i}/{len(pins)}", flush=True)
    t = pd.concat(tr)
    t["trade"] = t.PERMITTYPEDESCRIPTION.str.strip().map(BEL_TRADES)
    t = t[t.trade.notna()]
    trades = pd.DataFrame({"jurisdiction": "Bellevue", "permit": t.PERMITNUMBER, "trade": t.trade,
                           "address": t.SITEADDRESS.map(norm_addr), "pin": t.PARCELNUMBER, "applied": ms(t.APPLIEDDATE),
                           "issued": ms(t.ISSUEDDATE), "finaled": ms(t.FINALEDDATE), "status": t.PERMITSTATUS,
                           "contractor": t.CONTRACTOR.fillna("").map(clean_contractor), "description": t.PROJECTDESCRIPTION.str[:200]})
    return p, trades


ADAPTERS = {"seattle": seattle, "bellevue": bellevue}
if __name__ == "__main__":
    which = sys.argv[1:] or list(ADAPTERS)
    P, T = [], []
    for k in which:
        print("==", k, flush=True)
        p, t = ADAPTERS[k]()
        p.to_csv(OUT + f"city_projects_{k}.csv", index=False); t.to_csv(OUT + f"city_trades_{k}.csv", index=False)
        print(k, "projects", len(p), "| trades", len(t), "| with contractor", (p.contractor.str.len() > 0).sum(), flush=True)
