"""Zoning rules the screen applies: how many homes a lot allows and what the zone requires.

Sources (read Oct 2026):
- Seattle NR: "Summary of Updated Rules in Neighborhood Residential Zones", City of Seattle, January 2026 (CB 120993).
- Shoreline MUR: Shoreline Municipal Code 20.50.020 (minimum densities, heights); affordable housing SMC 20.40.235.
- Shoreline NR1-NR3: SMC 20.50.020 Table 1 (Ord 1072, the Unified Development Code, adopted 2026-10-05), as in ArchDraw's zoning data.
- Washington HB 1110 (RCW 36.70A.635): at least 4 homes per lot, 6 within 1/4 mile of a major transit stop or with 2 affordable.
Anything not covered here returns confirm=True: check the code or ask the city before relying on it.
"""
import math

SEATTLE_NR = "https://seattle.gov/documents/Departments/OPCD/SeattlePlan/OneSeattlePlanUpdatedNRZoneStandardsJanuary2026.pdf"
SHORELINE_MUR = "https://ecode360.com/49767881"
MUR = {"MUR-35": (12, 35, False), "MUR-45": (18, 45, True), "MUR-70": (48, 70, True)}   # min homes/acre, height ft, affordable required
SHORELINE_NR = "https://ecode360.com/49767815"
# Shoreline NR (numbered the other way from Seattle: NR1 is the densest): homes per lot and sq ft of lot per home, the same within
# 1/2 mile of a Link station, min new lot sf, base height ft (+5 with a pitched roof), hardscape cap. NR1 has no maximum (bulk-limited).
SHO_NR = {"NR1": (None, None, None, None, 2500, 35, "50% for 1 home, 75% for 2 or more"),
          "NR2": (4, 1250, 4, 1250, 5000, 30, "50% for 1 home, 60% for 2 or more"),
          "NR3": (3, 2400, 4, 1800, 7200, 23, "50%")}


def zone_rules(city, zone, lot_sf, critical_share=0.0, near_major_transit_qmi=False, near_major_transit_hmi=False):
    """returns dict: homes (by right), split_lots, height, coverage, far, parking, affordable, notes, source, confirm"""
    z = (zone or "").upper().replace(" ", "")
    out = dict(city=city, zone=zone, lot_sf=lot_sf, homes=None, homes_stacked=None, split_lots=None, height_ft=None, coverage=None,
               far=None, parking="", affordable="", notes=[], source="", confirm=False)
    usable = max(0.0, 1 - critical_share)
    if city == "Seattle" and z.startswith("NR"):
        base = max(int(lot_sf // 1250), 6 if near_major_transit_qmi else 4)
        homes = max(1, math.floor(base * usable)) if critical_share > 0 else base
        out.update(homes=homes, homes_stacked=int(lot_sf * usable // 600), split_lots=int(lot_sf // 5000), height_ft="32 (42 with 3+ homes and a 20 ft front setback)",
                   coverage="50%", far="1.6 at 1 home per 1,600 sf or denser (stacked flats 1.8-2.0)",
                   parking="none" if near_major_transit_hmi else "1 per 2 homes; none for homes of 1,200 sf or less",
                   affordable="not required (6 homes allowed if 2 are affordable)", source=SEATTLE_NR)
        if critical_share > 0: out["notes"].append(f"Density cut by {round(100 * critical_share)}% for critical areas on the lot")
        out["notes"].append("New parent lots must be 5,000 sf or more; unit lots have no minimum")
    elif city == "Shoreline" and z in MUR:
        d, h, aff = MUR[z]
        out.update(homes=f"at least {math.ceil(lot_sf / 43560 * d)} (minimum density {d}/acre; no maximum, bulk limits apply)",
                   height_ft=h, coverage="hardscape up to 85-90%", parking="none within 1/2 mile of a major transit stop" if near_major_transit_hmi else "see SMC 20.50",
                   affordable="required (confirm the for-sale townhome exemption)" if aff else "voluntary", source=SHORELINE_MUR)
        if z == "MUR-70": out["notes"].append("Side and rear setbacks may be 15 ft; confirm at a pre-application meeting")
    elif city == "Shoreline" and z in SHO_NR:
        per, sf, tper, tsf, min_lot, h, hard = SHO_NR[z]
        if near_major_transit_hmi and tper: per, sf = tper, tsf
        if per is None:
            homes = f"no maximum (bulk limits apply; at least {max(1, math.ceil(lot_sf / 2500))} at 1 per 2,500 sf)"
        else:
            base = max(int(lot_sf // sf), per)
            homes = max(1, math.floor(base * usable)) if critical_share > 0 else base
            if critical_share > 0: out["notes"].append(f"Density cut by {round(100 * critical_share)}% for critical areas on the lot")
        out.update(homes=homes, split_lots=int(lot_sf // min_lot), height_ft=f"{h} ({h + 5} with a pitched roof)", coverage=f"hardscape {hard}",
                   parking="SMC 20.50.390; state law caps it at 1 per home", affordable="voluntary: affordable homes can exceed the count (SMC 20.40.230)",
                   source=SHORELINE_NR)
        out["notes"].append(f"New lots must be {min_lot:,} sf or more")
    elif z.startswith("NR") or z.startswith("R-") or z.startswith("RS"):
        out.update(homes=f"at least {6 if near_major_transit_qmi else 4} (state middle-housing floor)", confirm=True,
                   source="RCW 36.70A.635 (HB 1110); confirm the city's own code")
    else:
        out.update(confirm=True, source="Check the city code for this zone")
        out["notes"].append("Zone not modelled yet")
    return out
