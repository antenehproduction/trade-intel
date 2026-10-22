"""Drive-for-dollars: resolve the screenshot log to King County parcels and sort them into investment categories.
  python kc/kc_d4d.py <d4d_notes.txt>   (cwd = kit dir)
Notes format: NNN|KIND|location/address|note  (see data/drive_for_dollars).
- Explicit addresses / PINs (LISTING, ADDRESS, SIGN, PIN, some HAND) -> parcel via KingCo_ParcelAddress_locator -> "confirmed".
- Hand-written numbers that are only partly legible -> tried as addresses; a hit is "likely" (needs a look).
- Circled lots / marks without an address -> a review pin at the nearest intersection, with the screenshot, "review".
Assessor data (no names) decides the category. Writes data/drive_for_dollars/d4d_sites.json."""
import json, re, sys, time
import pandas as pd, requests

S = requests.Session(); S.headers["User-Agent"] = "TradeIntel research (public records)"
GEOCODE = "https://gismaps.kingcounty.gov/arcgis/rest/services/Address/%s/GeocodeServer/findAddressCandidates"
PARCELS = "https://gismaps.kingcounty.gov/arcgis/rest/services/Property/KingCo_Parcels/MapServer/0/query"
SRC = "data/kc_assessor/csv/"
OUT = "data/drive_for_dollars/d4d_sites.json"

# explicit entries whose address needs fixing up or splitting
ADDR_FIX = {
    "034": ["5430 26th Ave S, Seattle", "5436 26th Ave S, Seattle"],
    "230": ["2340 48th Ave SW, Seattle"], "236": ["735 N 95th St, Seattle"],
    "294": ["15305 27th Ave NE, Seattle"], "094": ["601 Roy St, Seattle"],
}
EXPLICIT_HAND = {"034"}  # 003 "15918" has no address point: review pin on the marked block
# partly legible hand-written numbers: candidate addresses tried in order, then the fallback intersection
LIKELY = {
    "004": ["104 NE 159th St, Shoreline"], "005": ["155 NE 155th St, Shoreline"],
    "007": ["16256 12th Ave NE, Shoreline", "16256 11th Ave NE, Shoreline"],
    "032": ["5412 25th Ave S, Seattle"], "132": ["10037 19th Ave SW, Seattle"],
    "164": ["7506 1st Ave NE, Seattle", "7506 2nd Ave NE, Seattle", "7506 Sunnyside Ave N, Seattle"],
    "169": ["2034 N 77th St, Seattle", "2034 N 78th St, Seattle"], "185": ["14508 Wallingford Ave N, Seattle"],
}
# circled lots / marks: nearest intersection (or block address) for a review pin
NEAR = {
    "003": "@-122.32870,47.74550",
    "002": "3rd Ave NE & NE 174th St, Shoreline", "004": "1st Ave NE & NE 159th St, Shoreline",
    "005": "2nd Ave NE & NE 155th St, Shoreline", "007": "12th Ave NE & NE 165th St, Shoreline",
    "009": "14th Ave NE & NE 124th St, Seattle", "010": "14th Ave NE & NE 125th St, Seattle",
    "014": "36th Ave S & S Spokane St, Seattle", "015": "17th Ave NE & NE 120th St, Seattle",
    "016": "Pinehurst Way NE & NE 120th St, Seattle", "017": "12th Ave NE & NE 95th St, Seattle",
    "018": "15th Ave NE & NE 95th St, Seattle", "020": "48th Ave SW & SW Charlestown St, Seattle",
    "021": "46th Ave SW & SW Charlestown St, Seattle", "022": "39th Ave SW & SW Forest St, Seattle",
    "023": "30th Ave SW & SW Adams St, Seattle", "025": "25th Ave NE & NE 170th St, Shoreline",
    "032": "25th Ave S & S Brandon St, Seattle", "033": "19th Ave E & E Roy St, Seattle",
    "039": "16th Ave & E Alder St, Seattle", "041": "14th Ave & E Spruce St, Seattle",
    "043": "16th Ave & E Spruce St, Seattle", "044": "16th Ave & E Spruce St, Seattle",
    "045": "15th Ave W & W Nickerson St, Seattle", "047": "15th Ave NE & NE 70th St, Seattle",
    "048": "12th Ave NE & NE 96th St, Seattle", "049": "12th Ave NE & NE 96th St, Seattle",
    "050": "15th Ave NE & NE 95th St, Seattle", "051": "15th Ave NE & NE 96th St, Seattle",
    "052": "Burke Ave N & N 44th St, Seattle", "053": "Bagley Ave N & N 43rd St, Seattle",
    "054": "Linden Ave N & N 89th St, Seattle", "055": "Fremont Ln N & N 39th St, Seattle",
    "056": "11th Ave E & E Republican St, Seattle", "057": "33rd Ave S & S Irving St, Seattle",
    "058": "32nd Ave S & S Massachusetts St, Seattle", "059": "32nd Ave S & S Irving St, Seattle",
    "060": "29th Ave S & S Jackson St, Seattle", "063": "15th Ave NE & NE 85th St, Seattle",
    "065": "24th Ave E & E John St, Seattle", "067": "17th Ave NW & NW 57th St, Seattle",
    "068": "Wallingford Ave N & N 103rd St, Seattle", "069": "Wallingford Ave N & N 97th St, Seattle",
    "070": "Wallingford Ave N & N 97th St, Seattle", "071": "5th Ave NE & NE 149th St, Shoreline",
    "072": "15th Ave NE & NE 140th St, Seattle", "073": "Meridian Ave N & N 113th St, Seattle",
    "078": "24th Ave E & E Madison St, Seattle", "080": "Military Rd S & S 175th St, SeaTac",
    "081": "3rd Ave W & W Dravus St, Seattle", "082": "3rd Ave W & W Dravus St, Seattle",
    "083": "Belmont Pl E & E Roy St, Seattle", "084": "24th Ave W & W Dravus St, Seattle",
    "087": "Greenwood Ave N & N 172nd St, Shoreline", "088": "6th Ave NW & NW 90th St, Seattle",
    "089": "SE 27th St & 64th Ave SE, Mercer Island", "090": "28th Ave S & E Yesler Way, Seattle",
    "091": "Broadway E & E Harrison St, Seattle", "092": "6th Ave S & S Spokane St, Seattle",
    "095": "5th Ave NE & NE 165th St, Shoreline", "096": "Dexter Ave N & Aloha St, Seattle",
    "097": "Chilberg Ave SW & 58th Pl SW, Seattle", "098": "Alki Ave SW & 63rd Ave SW, Seattle",
    "099": "24th Ave E & E Mercer St, Seattle", "102": "31st Ave & E Spring St, Seattle",
    "103": "Airport Way S & S Vale St, Seattle", "104": "8th Ave NW & NW 125th St, Seattle",
    "105": "8th Ave NW & NW 122nd St, Seattle", "106": "28th Ave S & S Charles St, Seattle",
    "107": "132nd Ave NE & NE 140th St, Kirkland", "108": "132nd Ave NE & NE 140th St, Kirkland",
    "109": "132nd Ave NE & NE 134th Pl, Kirkland", "110": "108th Ave NE & NE 134th St, Kirkland",
    "111": "147th Ave SE & SE 42nd Pl, Bellevue", "112": "S 276th St & Pacific Hwy S, Kent",
    "113": "Phinney Ave N & N 39th St, Seattle", "116": "35th Ave NE & NE 125th St, Seattle",
    "117": "33rd Ave S & S Orcas St, Seattle", "121": "Ashworth Ave N & N 137th St, Seattle",
    "123": "25th Ave S & S Plum St, Seattle", "124": "26th Ave E & Boyer Ave E, Seattle",
    "127": "21st Ave E & E John St, Seattle", "128": "Jones Ave NW & NW 73rd St, Seattle",
    "129": "Chilberg Ave SW & 58th Pl SW, Seattle", "130": "18th Ave NE & NE 192nd St, Shoreline",
    "131": "10th Ave NE & NE 180th St, Shoreline", "132": "19th Ave SW & SW 100th St, White Center",
    "133": "20th Ave SW & SW 98th St, Seattle", "134": "19th Ave SW & SW 98th St, Seattle",
    "135": "Greenwood Ave N & N Greenwood Dr, Shoreline", "151": "15th Ave NE & NE 107th St, Seattle",
    "164": "1st Ave NE & NE 75th St, Seattle", "169": "Meridian Ave N & N 77th St, Seattle",
    "172": "10th Ave NE & NE 155th St, Shoreline", "175": "14th Ave NE & NE 165th St, Shoreline",
    "185": "Wallingford Ave N & N 143rd St, Seattle", "219": "Fremont Ave N & N 107th St, Seattle",
    "220": "Fremont Ave N & N 109th St, Seattle", "223": "21st Ave S & S 128th St, SeaTac",
    "228": "49th Ave SW & SW Walker St, Seattle", "229": "2350 48th Ave SW, Seattle",
    "258": "1st Ave NE & N 130th St, Seattle", "259": "1st Ave NE & N 130th St, Seattle",
    "261": "1st Ave NE & N 130th St, Seattle", "285": "Greenwood Ave N & N 104th St, Seattle",
}


def get(url, **p):
    for i in range(4):
        try:
            r = S.get(url, params=p, timeout=60); r.raise_for_status(); return r.json()
        except Exception:
            if i == 3: raise
            time.sleep(2 * (i + 1))


# a listing's city can differ from the parcel's (unincorporated White Center / Boulevard Park mail as "Seattle"); only neighbours
NEARBY = {"Seattle": ["Burien", "Tukwila", "SeaTac", "Shoreline", "Lake Forest Park"], "Shoreline": ["Seattle", "Lake Forest Park"],
          "Burien": ["Seattle", "SeaTac", "Tukwila", "Normandy Park"], "Tukwila": ["Seattle", "Burien", "SeaTac"]}
NORM = {"STREET": "ST", "AVENUE": "AVE", "PLACE": "PL", "DRIVE": "DR", "WAY": "WAY", "BOULEVARD": "BLVD", "COURT": "CT"}


def toks(a):
    return [NORM.get(t, t) for t in re.sub(r"[^A-Z0-9 ]", " ", a.split(",")[0].upper()).split()]


def same(a, m):
    """every token of the typed street address (number, direction, name, type) must be in the match"""
    mt = set(toks(m)); return all(t in mt for t in toks(a))


def geocode(addr, intersection=False):
    if intersection:
        c = get(GEOCODE % "Composite_locator", SingleLine=addr, outSR=4326, maxLocations=2, f="json").get("candidates", [])
        c = [x for x in c if x["score"] >= 85]
        return {"lng": c[0]["location"]["x"], "lat": c[0]["location"]["y"], "match": c[0]["address"], "score": c[0]["score"], "pin": None} if c else None
    street = addr.split(",")[0].strip(); city = re.sub(r"\s*\d{5}.*", "", addr.split(",")[1]).strip() if "," in addr else ""
    ok_city = [city] + NEARBY.get(city, ["Seattle"]) if city and not re.match(r"^(WA|\d)", city) else []
    tries = [addr] + [f"{street}, {c}" for c in ok_city[1:]]
    for loc in ("KingCo_ParcelAddress_locator", "Composite_locator"):
        for t in tries:
            c = get(GEOCODE % loc, SingleLine=t, outSR=4326, outFields="PIN", maxLocations=5, f="json").get("candidates", [])
            c = [x for x in c if x["score"] >= 85 and same(street, x["address"])
                 and (not ok_city or any(k.upper() in x["address"].upper() for k in ok_city)
                      or x["address"].split(",")[1].strip() in ("WA", ""))]  # unincorporated: no city in the match
            if c:
                b = max(c, key=lambda x: x["score"])
                return {"lng": b["location"]["x"], "lat": b["location"]["y"], "match": b["address"], "score": b["score"],
                        "pin": (b.get("attributes") or {}).get("PIN") or None}
    return None


def parcel(pin=None, lng=None, lat=None):
    q = dict(outFields="PIN", returnGeometry="true", outSR=4326, f="json")
    if pin: q["where"] = f"PIN='{pin}'"
    else: q.update(geometry=f"{lng},{lat}", geometryType="esriGeometryPoint", inSR=4326, spatialRel="esriSpatialRelIntersects",
                   distance=15, units="esriSRUnit_Meter")
    f = get(PARCELS, **q).get("features", [])
    if not f: return None
    ring = max(f[0]["geometry"]["rings"], key=len)
    return {"pin": f[0]["attributes"]["PIN"], "site": "", "city": "",
            "clng": sum(x for x, y in ring) / len(ring), "clat": sum(y for x, y in ring) / len(ring), "ring": ring}


def assessor(pins):
    pins = set(pins); key = lambda d: d.Major.str.zfill(6) + d.Minor.str.zfill(4)
    par = []
    for ch in pd.read_csv(SRC + "EXTR_Parcel.csv", dtype=str, encoding="latin-1", chunksize=200_000,
                          usecols=["Major", "Minor", "DistrictName", "CurrentZoning", "PresentUse", "SqFtLot", "PropType"]):
        ch["PIN"] = key(ch); par.append(ch[ch.PIN.isin(pins)])
    par = pd.concat(par).set_index("PIN")
    rb = pd.read_csv(SRC + "EXTR_ResBldg.csv", dtype=str, encoding="latin-1",
                     usecols=["Major", "Minor", "Address", "NbrLivingUnits", "YrBuilt", "SqFtTotLiving", "Bedrooms", "BldgGrade", "Condition", "Stories"])
    rb["PIN"] = key(rb); rb = rb[rb.PIN.isin(pins)]
    acct = []
    for ch in pd.read_csv(SRC + "EXTR_RPAcct_NoName.csv", dtype=str, encoding="latin-1", chunksize=300_000,
                          usecols=["Major", "Minor", "BillYr", "ApprLandVal", "ApprImpsVal"]):
        ch["PIN"] = key(ch); acct.append(ch[ch.PIN.isin(pins)])
    acct = pd.concat(acct).sort_values("BillYr").groupby("PIN").last()
    lu = pd.read_csv(SRC + "EXTR_LookUp.csv", dtype=str, encoding="latin-1")
    lu = lu[lu.LUType.str.strip() == "102"]; use = dict(zip(lu.LUItem.str.strip(), lu.LUDescription.str.strip()))
    out = {}
    for p in pins:
        d = {}
        if p in par.index:
            r = par.loc[p]
            d.update(proptype=(r.PropType or "").strip(), juris=(r.DistrictName or "").strip().title(), zoning=(r.CurrentZoning or "").strip(),
                     use=use.get(str(r.PresentUse).strip(), ""), lot=int(float(r.SqFtLot or 0)))
        b = rb[rb.PIN == p]
        if len(b):
            d.update(site=" ".join(str(b.Address.iloc[0]).split()).title(), bldgs=len(b), units=int(b.NbrLivingUnits.astype(float).sum()), yb=int(b.YrBuilt.astype(float).min()),
                     sqft=int(b.SqFtTotLiving.astype(float).sum()), beds=int(b.Bedrooms.astype(float).sum()),
                     grade=int(b.BldgGrade.astype(float).max()), cond=int(b.Condition.astype(float).min()),
                     stories=float(b.Stories.astype(float).max()))
        if p in acct.index:
            a = acct.loc[p]; d.update(land=int(float(a.ApprLandVal or 0)), imp=int(float(a.ApprImpsVal or 0)), taxyr=a.BillYr)
        out[p] = d
    return out


COMMERCIAL = re.compile(r"^(NC|C\d|CB|BN|BC|MUR|MB|NB|CBD|DMC|DMR|SM|MU|TC|IB|IG|IC|UV|CM|MR|NCC|RB|BP|GC)")
MULTI = re.compile(r"^(LR|MR|HR|R-?(12|18|24|48)|RM|MF|R-?(8|9|10)\b|RMF|RMH)")
COND = {1: "Poor", 2: "Fair", 3: "Average", 4: "Good", 5: "Very good"}


def categorize(d, flag_kind):
    """Primary category + the reasons. Order: vacant > teardown > lot split / middle housing > fixer / value-add."""
    land, imp, lot = d.get("land", 0), d.get("imp", 0), d.get("lot", 0)
    tot = land + imp; share = land / tot if tot else 0
    zoning, use = d.get("zoning", ""), d.get("use", "")
    why, cats = [], []
    nonres = bool(COMMERCIAL.match(zoning) or re.match(r"^(I\d|IG|IB|IC|M\d|MIC|BP|O)", zoning))
    if d.get("pin", "").endswith("0000") and not d.get("bldgs"):
        return "Fixer / value-add", [], ["condominium / unit-lot parcel: the unit itself is not in the residential extract, check the unit"]
    if not d.get("bldgs") and imp < 25_000:
        cats.append("Vacant land"); why.append(f"no building on record, improvements ${imp:,}")
    if d.get("bldgs") and (share >= .80 or imp < 100_000 or (d.get("yb", 3000) < 1950 and d.get("grade", 9) <= 6 and d.get("sqft", 9e9) < 1300)):
        cats.append("Teardown / rebuild")
        why.append(f"land is {share:.0%} of assessed value" if share >= .8 else
                   f"improvements only ${imp:,}" if imp < 100_000 else f"{d['yb']} grade-{d['grade']} {d['sqft']:,} sf house")
    if not nonres and (d.get("yb", 0) < 1990 or not d.get("bldgs")) and (lot >= 9_000 or (lot >= 6_000 and MULTI.match(zoning))):
        cats.append("Lot split / middle housing"); why.append(f"{lot:,} sf lot, zoned {zoning or 'n/a'}")
    fx = []
    if d.get("cond") and d["cond"] <= 2: fx.append(f"condition {COND[d['cond']]}")
    if 2 <= d.get("units", 0) <= 4 or "Duplex" in use or "Triplex" in use or "4-Plex" in use: fx.append(f"{d.get('units') or ''} units ({use})".replace("  ", " "))
    if "Apartment" in use: fx.append(use)
    if nonres: fx.append(f"commercial / industrial zoning {zoning}")
    if d.get("yb") and d["yb"] < 1965 and d.get("grade", 9) <= 7 and not cats: fx.append(f"{d['yb']} grade-{d['grade']} house")
    if fx: cats.append("Fixer / value-add"); why += fx
    if not cats:
        cats.append("Fixer / value-add"); why.append("you flagged it; no strong Assessor signal (check condition in person)")
    return cats[0], cats[1:], why


def main(notes):
    rows = [l.rstrip("\n").split("|") for l in open(notes, encoding="utf-8") if re.match(r"^\d{3}\|", l)]
    sites, review, misses = {}, [], []
    for r in rows:
        n, kind, loc, note = (r + ["", "", "", ""])[:4]
        if kind in ("DOT", "NAV", "DUP", "SKIP"): continue
        explicit = kind in ("LISTING", "ADDRESS", "SIGN", "PIN") or n in EXPLICIT_HAND
        hits = []
        if kind == "PIN":
            p = parcel(pin=loc.strip())
            if p: hits.append(({"lng": p["clng"], "lat": p["clat"], "match": p["site"], "score": 100, "pin": p["pin"]}, "confirmed"))
        elif explicit:
            addrs = ADDR_FIX.get(n) or [re.sub(r"\s+(APT|#|UNIT)\s*\S+.*?(?=,)", "", loc.split("|")[0]).strip()]
            for a in addrs:
                g = geocode(a)
                if g: hits.append((g, "confirmed"))
                else: misses.append((n, a))
        elif n in LIKELY:
            for a in LIKELY[n]:
                g = geocode(a)
                if g and g["score"] >= 95 and g.get("pin"):
                    hits.append((g, "likely")); break
        if not hits and n in NEAR:
            if NEAR[n].startswith("@"):
                x, y = map(float, NEAR[n][1:].split(",")); g = {"lng": x, "lat": y, "match": "marked block (from the screenshot)"}
            else: g = geocode(NEAR[n], intersection=" & " in NEAR[n])
            if g: review.append({"ids": [n], "lng": round(g["lng"], 6), "lat": round(g["lat"], 6), "near": g["match"], "what": loc, "note": note, "kind": kind})
            else: misses.append((n, NEAR[n]))
            continue
        if not hits and not explicit: misses.append((n, loc)); continue
        for g, status in hits:
            pin = g.get("pin")
            p = (parcel(pin=pin) if pin else None) or parcel(lng=g["lng"], lat=g["lat"])
            if not p: misses.append((n, g["match"])); continue
            s = sites.setdefault(p["pin"], {"pin": p["pin"], "ids": [], "addr": p["site"] or g["match"], "city": p["city"],
                                            "lng": round(p["clng"] or g["lng"], 6), "lat": round(p["clat"] or g["lat"], 6),
                                            "status": status, "seen": [], "kind": kind,
                                            "ring": [[round(x, 6), round(y, 6)] for x, y in p["ring"]]})
            if n not in s["ids"]: s["ids"].append(n)
            if status == "confirmed": s["status"] = "confirmed"
            s["seen"].append(f"#{n} {kind.lower()}: {loc}" + (f" ({note})" if note else ""))
        time.sleep(.2)
    A = assessor(sites.keys())
    for p, s in sites.items():
        d = A.get(p, {}); d["pin"] = p; s.update(d)
        if not s["addr"] and d.get("site"): s["addr"] = d["site"] + (", " + d["juris"] if d.get("juris") else "")
        s["cat"], s["also"], s["why"] = categorize(d, s["kind"])
    out = {"sites": sorted(sites.values(), key=lambda s: (s["cat"], s["addr"])), "review": review, "unresolved": misses}
    json.dump(out, open(OUT, "w", encoding="utf-8"), indent=1)
    print(f"sites {len(sites)}  review pins {len(review)}  unresolved {len(misses)}")
    for c in sorted({s['cat'] for s in sites.values()}): print(" ", c, sum(s["cat"] == c for s in sites.values()))
    for m in misses: print("  miss", m)


if __name__ == "__main__":
    main(sys.argv[1])
