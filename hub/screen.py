"""SOP 1 screen card: every constraint on one lot, the homes it allows, the never-buy checks and a pursue / watch / reject call.

  python -m hub.screen 2826049121            (PIN)
  python -m hub.screen "2201 NE 120th St"     (address; slower, scans the parcel list once)
Writes data/hub/screens/<pin>.json and <pin>.md. Run with cwd = kit dir.
No owner or taxpayer names are read or written.
"""
import glob, json, math, os, re, sys

from .config import CRITERIA, DATA, HUB, ZIP_SALE_RATIO, SALE_RATIO_DEFAULT, DOC_URL, TARGET_ZIPS
from .gis import parcel, measure, slope, layers_for
from .rules import zone_rules
from .rates import rates

DENSITY_CUT = {"sea_steep", "sea_kslide", "sea_wetland", "sea_riparian", "sea_flood", "sho_slope", "sho_wetland", "sho_wetland_buf", "sho_stream_buf",
               "sho_flood", "kc_landslide", "kc_steep", "kc_wetland"}
ARTERIAL = {1: "arterial", 4: "highway", 5: "freeway", "PA": "principal arterial", "MA": "minor arterial", "CA": "collector arterial", "I": "interstate"}
DIRS = ("NE", "NW", "SE", "SW", "N", "S", "E", "W")


def street_name(it):
    """'NE 120th St' from Seattle (ORD_*) or Shoreline (STREET_NAM ...) street fields"""
    keys = ("ORD_PRE_DIR", "ORD_STREET_NAME", "ORD_STREET_TYPE", "ORD_SUF_DIR") if "ORD_STREET_NAME" in it else ("PRE_DIR", "STREET_NAM", "STREET_TYP", "SUF_DIR")
    words = " ".join(str(it.get(k) or "") for k in keys).split()
    words = [{"AV": "Ave"}.get(w, w if w in DIRS else (w.lower() if w[0].isdigit() else w.title())) for w in words]
    return " ".join(words)


def find_pin(text):
    if re.fullmatch(r"\d{10}", text.strip()): return text.strip()
    key = re.sub(r"\s+", " ", text.upper().split(",")[0]).strip()
    key = re.sub(r"(\s+(SEATTLE|SHORELINE|WA|\d{5}))+$", "", key).strip()
    for f in sorted(glob.glob(os.path.join(DATA, "kc", "county_parcels", "*.json"))):
        for r in json.load(open(f)):
            a = re.sub(r"\s+", " ", str(r[1] or "").upper())
            if a == key or a.startswith(key + " "): return r[0]
    raise SystemExit(f"No parcel found for '{text}'")


_P, _T = None, None   # target-list parcels and rows, loaded once per run (a batch screens many lots)
FACT_COLS = ["zone", "lot", "use", "sf", "beds", "baths", "yb", "cond", "oil", "av_land", "av_imps", "arm_date", "arm_price", "power", "noise", "topo"]


def facts(pin):
    """lot, house, value and tenure from the target-list data (target ZIPs); empty outside them"""
    global _P
    import pandas as pd
    try:
        if _P is None: _P = pd.read_pickle(os.path.join(DATA, "kc", "target", "parcels.pkl"))[FACT_COLS]
        P = _P
        if pin not in P.index: return {}
        r = P.loc[pin]
        g = lambda v: None if (v is None or pd.isna(v)) else v
        n = lambda v: g(v) or 0
        return dict(zone=g(r.zone), lot_sf=int(r.lot) if g(r.lot) else None, use=g(r.use), house_sf=int(n(r.sf)), beds=int(n(r.beds)),
                    baths=float(n(r.baths)), year_built=int(n(r.yb)), condition=int(n(r.cond)), oil_heat=bool(n(r.oil)),
                    assessed=int(n(r.av_land) + n(r.av_imps)), assessed_land=int(n(r.av_land)),
                    last_market_sale=r.arm_date.strftime("%Y-%m") if g(r.arm_date) is not None else None,
                    last_market_price=int(r.arm_price) if g(r.arm_price) is not None else None,
                    power_lines=bool(n(r.power)), traffic_noise=bool(n(r.noise)), topography_flag=bool(n(r.topo)))
    except FileNotFoundError:
        return {}


def target_row(pin):
    global _T
    if _T is None:
        path = os.path.join(DATA, "kc", "target", "targets.json")
        _T = {r["pin"]: r for r in json.load(open(path))["rows"]} if os.path.exists(path) else {}
    return _T.get(pin)


def screen(pin):
    p = parcel(pin); fx = facts(pin); city = p["city"] or ""
    res = {l["key"]: measure(l, p) for l in layers_for(city)}
    sl = slope(p); rt = rates()
    lot_sf = fx.get("lot_sf")
    if not lot_sf:
        from .gis import lot_polygon
        lot_sf = round(lot_polygon(p)[1].area * 10.7639)
    # zoning: the city layer is current; the Assessor code can lag (Seattle merged NR1-3 into NR in 2026)
    zl = res.get("sea_zoning") or res.get("sho_zoning") or {}
    zones = [(it.get("ZONING") or it.get("CURR_ZONE"), it["share"]) for it in zl.get("items", [])]
    zone = zones[0][0] if zones else fx.get("zone")
    crit = max([res[k]["share"] for k in DENSITY_CUT if k in res and res[k].get("share")] or [0])
    link_ft = res.get("link", {}).get("nearest_ft")
    qmi = bool(link_ft is not None and link_ft <= 1320)
    hmi = bool(res.get("sea_mts", {}).get("hit") or res.get("sea_hb1110", {}).get("hit") or (link_ft is not None and link_ft <= 2640))
    rules = zone_rules(city, zone, lot_sf, crit, qmi, hmi)
    if len([z for z in zones if z[1] >= 0.1]) > 1: rules["notes"].append("Lot spans " + " and ".join(f"{z} ({round(100 * s)}%)" for z, s in zones))
    if fx.get("zone") and zone and fx["zone"] != zone: rules["notes"].append(f"Assessor still lists {fx['zone']}; the city map shows {zone}")
    t = target_row(pin)
    street_items = (res.get("sea_streets") or res.get("sho_streets") or {}).get("items", [])
    streets = []
    for it in street_items:
        nm = street_name(it)
        if nm and nm not in streets: streets.append(nm)
    site = dict(frontage=streets, link_station=(res.get("link", {}).get("items") or [{}])[0].get("NAME"), link_ft=link_ft)
    if t: site.update(corner=bool(t["corner"]), alley=bool(t["alley"]), house_position=t["pos"], open_side_ft=t["open_ft"], coverage_pct=t["cov"], bus_stop_ft=t["bus"], school_ft=t["sch"])

    # ---------- never-buy checks ----------
    checks = []
    def chk(name, status, detail): checks.append(dict(check=name, status=status, detail=detail))
    chk("Target area", "ok" if p["zip"] in TARGET_ZIPS else "flag", f"ZIP {p['zip']} is " + (f"one of the {len(TARGET_ZIPS)} target ZIPs" if p["zip"] in TARGET_ZIPS else f"outside the {len(TARGET_ZIPS)} target ZIPs"))
    slide = {k: res[k]["share"] for k in ("sea_steep", "sea_pslide", "sea_kslide", "sho_slope", "kc_landslide", "kc_steep") if res.get(k, {}).get("hit")}
    if res.get("sea_kslide", {}).get("hit"): chk("Steep slope or landslide", "stop", "Known slide recorded on this property")
    elif slide and max(slide.values()) >= .25: chk("Steep slope or landslide", "stop", f"Hazard area covers {round(100 * max(slide.values()))}% of the lot")
    elif slide: chk("Steep slope or landslide", "flag", f"Hazard area touches {round(100 * max(slide.values()))}% of the lot")
    elif sl.get("grade_pct", 0) > 15: chk("Steep slope or landslide", "flag", f"Lot grade about {sl['grade_pct']}%")
    else: chk("Steep slope or landslide", "ok", f"No hazard mapped; lot grade about {sl.get('grade_pct', '?')}%, {sl.get('relief_ft', '?')} ft of relief")
    wet = {k: res[k]["share"] for k in ("sea_wetland", "sea_riparian", "sho_wetland", "sho_wetland_buf", "sho_stream_buf", "kc_wetland") if res.get(k, {}).get("hit")}
    stream = res.get("kc_stream", {}).get("nearest_ft")
    if wet and max(wet.values()) >= .25: chk("Wetland or stream", "stop", f"Wetland/stream area covers {round(100 * max(wet.values()))}% of the lot")
    elif wet or (stream is not None and stream <= 100): chk("Wetland or stream", "flag", (f"{round(100 * max(wet.values()))}% of the lot in a wetland or buffer" if wet else f"Stream {stream} ft away"))
    else: chk("Wetland or stream", "ok", "None mapped on or next to the lot")
    fz = [it.get("FLD_ZONE") for it in res.get("fema_flood", {}).get("items", [])]
    if any(z and z.startswith(("A", "V")) for z in fz): chk("Flood zone", "stop", "FEMA zone " + ", ".join(z for z in fz if z))
    elif res.get("sea_flood", {}).get("hit") or res.get("sho_flood", {}).get("hit"): chk("Flood zone", "flag", "City flood-prone area")
    else: chk("Flood zone", "ok", "FEMA zone " + (", ".join(z for z in fz if z) or "not mapped"))
    arts = [it for it in street_items if (it.get("ARTERIAL_CODE") if "ARTERIAL_CODE" in it else it.get("STREETCLASS")) in ARTERIAL]
    if arts:
        a = arts[0]; kind = ARTERIAL[a.get("ARTERIAL_CODE") if "ARTERIAL_CODE" in a else a.get("STREETCLASS")]
        chk("Busy street", "flag", f"Fronts {'an' if kind[0] in 'aeiou' else 'a'} {kind}: {street_name(a)}" + (f", {a['SpeedMPH']} mph" if a.get("SpeedMPH") else ""))
    elif fx.get("traffic_noise"): chk("Busy street", "flag", "Assessor notes traffic noise")
    else: chk("Busy street", "ok", "No arterial frontage found")
    chk("Power lines", "flag" if fx.get("power_lines") else "ok", "Assessor notes power lines" if fx.get("power_lines") else "None noted by the Assessor")
    tr = res.get("sea_crowns", {})
    if tr:
        big = tr.get("large_on_lot", 0)
        chk("Large trees", "flag" if big else "ok", f"{tr.get('trees_on_lot', 0)} trees centred on the lot, {big} at 50 ft+ tall or 40 ft+ wide; "
            f"canopy covers {round(100 * tr.get('canopy_share', 0))}% of the lot" + ("; arborist report needed" if big else ""))
    else:
        chk("Large trees", "flag", "No LiDAR tree layer for this city yet; check on site")
    sewer = res.get("sea_sewer") or res.get("sho_sewer") or {}
    chk("Sewer available", "ok" if sewer.get("hit") else "flag", (f"Sewer main {sewer['nearest_ft']} ft away" if sewer["nearest_ft"] else "Sewer main touches the lot (check for an easement)") if sewer.get("hit") else "No sewer found within 200 ft (possible septic or long side sewer)")
    if res.get("sho_easement", {}).get("hit") or res.get("kc_title_notice", {}).get("hit"):
        chk("Title encumbrance", "flag", "Recorded easement or sensitive-area notice touches the lot; review the title report")
    if res.get("sea_schools", {}).get("hit"):
        chk("Next to a school", "flag", f"{res['sea_schools']['items'][0].get('school_name')} within {res['sea_schools']['nearest_ft']} ft")
    bus = site.get("bus_stop_ft") if t else res.get("sho_stops", {}).get("nearest_ft")
    link_txt = f"{site['link_station']} {link_ft / 5280:.1f} mi" if link_ft is not None else "no Link station within 2 mi"
    if (bus is not None and bus <= 1320) or qmi: chk("Transit", "ok", (f"Bus stop {bus:,} ft away; " if bus is not None else "") + link_txt)
    else: chk("Transit", "flag", (f"Nearest bus stop {bus:,} ft (over 1/4 mile); " if bus is not None else "No bus stop data; ") + link_txt)
    av = fx.get("assessed"); likely = round(av * ZIP_SALE_RATIO.get(p["zip"], SALE_RATIO_DEFAULT), -3) if av else None
    if t and t.get("price"): av, likely = t["av"], t["price"]   # the target list reads every tax account on the lot; use its figure
    if likely and likely > CRITERIA["max_likely_price"]: chk("Price ceiling", "stop", f"Likely price ${likely:,.0f} is over ${CRITERIA['max_likely_price']:,}")

    # ---------- quick numbers + the call ----------
    quick = dict(assessed=av, likely_price=likely, mortgage_30y=rt.get("MORTGAGE30US", {}).get("pct"), mortgage_date=rt.get("MORTGAGE30US", {}).get("date"))
    if t:
        quick.update(target_tier=t["tier"], best_plan=t["plan_label"], finished_value=t["arv"], work=t["work"],
                     max_offer_65=round(CRITERIA["rule70_low"] * t["arv"] - t["work"], -3), max_offer_70=round(CRITERIA["rule70_high"] * t["arv"] - t["work"], -3))
    stops = [c for c in checks if c["status"] == "stop"]; flags = [c for c in checks if c["status"] == "flag"]
    if stops: call, why = "Reject", stops[0]["detail"]
    elif t and likely and quick["max_offer_70"] >= likely: call, why = "Pursue", "Meets the 70% rule at the likely price"
    elif t and likely and quick["max_offer_70"] >= .85 * likely: call, why = "Pursue with terms", "Meets the 70% rule within 15% of the likely price"
    elif t and likely and quick["max_offer_70"] >= .75 * likely: call, why = "Watch", "Needs 15-25% off the likely price"
    else: call, why = "Study", "Not scored on the target list; run SOP 2-3"
    out = dict(pin=pin, address=p["addr"], zip=p["zip"], city=city, call=call, why=why, facts=fx, zone=zone, zones=zones, rules=rules, site=site,
               checks=checks, slope=sl, layers=res, quick=quick, criteria_doc=DOC_URL)
    d = os.path.join(HUB, "screens"); os.makedirs(d, exist_ok=True)
    json.dump(out, open(os.path.join(d, f"{pin}.json"), "w"), indent=1, default=str)
    open(os.path.join(d, f"{pin}.md"), "w", encoding="utf-8").write(markdown(out))
    return out


def markdown(s):
    m = lambda v: f"${v:,.0f}" if isinstance(v, (int, float)) and v else "n/a"
    f, r, q = s["facts"], s["rules"], s["quick"]
    lines = [f"# Screen · {s['address']}, {s['city']} {s['zip']}", "", f"PIN {s['pin']} · call: **{s['call']}** ({s['why']})", ""]
    if f: lines += [f"Lot {f.get('lot_sf', 0):,} sf · zone {s['zone']} · {f.get('house_sf', 0):,} sf house, {f.get('beds')} bd / {f.get('baths'):g} ba, built {f.get('year_built')}"
                    f"{' · oil heat' if f.get('oil_heat') else ''} · assessed {m(f.get('assessed'))} · last market sale {f.get('last_market_sale') or 'none on record'}", ""]
    lines += ["## What the zone allows", "", f"- Homes by right: {r['homes']}" + (f" (stacked flats: {r['homes_stacked']})" if r.get("homes_stacked") else ""),
              f"- Split into parent lots: {r['split_lots']}" if r.get("split_lots") else "", f"- Height: {r['height_ft']} · lot coverage: {r['coverage']}" if r.get("height_ft") else "",
              f"- Parking: {r['parking']}" if r.get("parking") else "", f"- Affordable housing: {r['affordable']}" if r.get("affordable") else ""]
    lines += [f"- {n}" for n in r["notes"]] + [f"- Source: {r['source']}" + (" (confirm with the city)" if r["confirm"] else ""), ""]
    st = s["site"]; ft = lambda v: f"{v:,} ft" if isinstance(v, (int, float)) else "n/a"
    lines += ["## Site fit", "", f"- Fronts: {', '.join(st['frontage']) or 'n/a'}"]
    if "corner" in st:
        lines += [f"- Corner lot: {'yes' if st['corner'] else 'no'} · alley: {'yes' if st['alley'] else 'no'}",
                  f"- House sits toward the {st['house_position']} side; widest open side yard {ft(st['open_side_ft'])}; house covers {st['coverage_pct']}% of the lot",
                  f"- Nearest bus stop {ft(st['bus_stop_ft'])} · nearest school {ft(st['school_ft'])}"]
    lines += [f"- Link light rail: {st['link_station']}, {ft(st['link_ft'])}" if st.get("link_ft") is not None else "- Link light rail: none within 2 mi", ""]
    lines += ["## Never-buy checks", "", "| Check | Result | Detail |", "| --- | --- | --- |"]
    lines += [f"| {c['check']} | {c['status'].upper()} | {c['detail']} |" for c in s["checks"]]
    lines += ["", "## Every layer checked", "", "| Group | Layer | Result |", "| --- | --- | --- |"]
    for k, v in s["layers"].items():
        if v.get("error"): res = "not reachable: " + v["error"][:60]
        elif "share" in v: res = (f"{round(100 * v['share'])}% of lot" + (": " + ", ".join(str(next((x for kk, x in it.items() if kk != 'share' and x not in (None, '', ' ')), '')) for it in v["items"][:3]) if v["items"] else "")) if v["hit"] else "none"
        elif "trees_on_lot" in v: res = f"{v['trees_on_lot']} on lot ({v['large_on_lot']} large), {v['overhanging']} overhanging, canopy {round(100 * v['canopy_share'])}%"
        elif v.get("hit"):
            near = [str(x) for kk, x in v["items"][0].items() if kk != "ft" and x not in (None, "", " ", 0) and not kk.startswith(("ARTERIAL", "ST_CODE", "SEGMENT"))]
            res = f"{v['n']} within range, nearest {v['nearest_ft']:,} ft" + (f" ({' '.join(near)})" if near else "")
        else: res = "none within range"
        lines.append(f"| {v.get('group', '')} | {v['label']} | {res} |")
    sl = s["slope"]
    lines += ["", f"Slope (USGS 3DEP): " + (f"{sl['grade_pct']}% overall grade, steepest pitch {sl['steepest_pct']}%, {sl['relief_ft']} ft of relief, falls toward {sl['falls_toward']}" if "grade_pct" in sl else sl.get("error", "n/a")), ""]
    lines += ["## Quick numbers", "", f"- Likely price {m(q.get('likely_price'))} (assessed {m(q.get('assessed'))} × ZIP sale ratio)",
              f"- 30-year mortgage rate {q.get('mortgage_30y')}% ({q.get('mortgage_date')}, FRED)"]
    if "target_tier" in q:
        lines += [f"- Target list: {q['target_tier']} · best plan: {q['best_plan']}",
                  f"- 65-70% rule: max offer {m(q['max_offer_65'])} to {m(q['max_offer_70'])} (finished value {m(q['finished_value'])}, work {m(q['work'])})"]
    lines += ["", f"Criteria: {s['criteria_doc']}"]
    return "\n".join(l for l in lines if l is not None)


if __name__ == "__main__":
    pin = find_pin(" ".join(sys.argv[1:]))
    s = screen(pin)
    print(markdown(s))
