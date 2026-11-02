"""Deal system settings.

CRITERIA mirrors the "Investment criteria" table of the Deal System Plan & SOP
(https://claude.ai/artifact/YVYu7RHbry5cQi9eF6G1Ck). Change the doc first, then this file.
LAYERS is the data hub's registry of public map layers (Phase 1): each entry says where the layer lives,
which city it covers, what to measure on a lot, and which fields may be read. Fields are an allow-list:
no layer is ever read for personal names (Shoreline's easement layer has grantor/grantee; they are not listed).
"""
import json, os

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(KIT, "data")
HUB = os.path.join(DATA, "hub")
DOC_URL = "https://claude.ai/artifact/YVYu7RHbry5cQi9eF6G1Ck"
UA = {"User-Agent": "kc-trade-intel/1.0 (deal research; public records)"}

CRITERIA = {
    "profit_min_roc": 0.20,           # sales must earn at least 20% on cost (owner, 2026-11-01: a must)
    "profit_min_net": 250_000,        # a target, not a bar: below it is fine depending on the project (owner, 2026-11-01)
    "profit_net_required": False,     # True makes $250k net a bar again, on top of the 20%
    "rule70_low": 0.65,               # purchase + all work at most 65-70% of finished value (owner, 2026-10-26)
    "rule70_high": 0.70,
    "keeper_cushion_mo": 500,         # rent covers payment + tax + insurance + $500
    "appreciation_yr": 0.07,          # values roughly double in 10 years
    "construction_ltc": 0.90,
    "construction_ltv": 0.85,
    "hold_ltv": 0.75,
    "hold_dscr": 1.30,                # owner, 2026-10-26 (was 1.20)
    "lot_min_sf": 7_000,
    "owner_years_min": 20,
    "max_likely_price": 1_500_000,
    "hard_cost_hired_sf": 260,
    "hard_cost_owner_sf": 230,
}

# Deal grades (SOP 6, the pipeline board): how close the offer menu gets to market value, where market value is the median of the
# screen's estimate, the comps' as-is value and the Zestimate. A: the clean offer (A) lands; B: a structured offer (B or C) lands;
# C: the best offer reaches the floor, so only a motivated seller takes it; D: below the floor, or a hard stop. One letter off when
# the values disagree by more than the spread. Your own grade always wins over this one.
GRADING = {
    "offer_lands": 0.85,              # an offer at 85% of market value or more can land (was the pipeline's watch line)
    "offer_floor": 0.70,
    "values_spread_max": 0.35,        # (highest - lowest) / median of the market values
    "recent_sale_years": 2,           # a market sale this recent means a new owner: grade D
}

# New-build exception to the 70% rule (owner, 2026-10-27): building costs alone often pass 70% of resale, so a build plan may skip the
# 70% rule, but only when all three hold: an optimal location, a higher profit margin, and less development risk. The price is the
# highest that keeps all three; the deal still waits for your sign-off (bucket Close) before an offer.
BUILD_EXCEPTION = {
    "townhome_sf_min": 550,           # location: new townhomes nearby resell at $550/sf or more ...
    "link_ft_max": 2_640,             # ... or a Link station is within half a mile
    "net_min": 250_000,               # margin: both, not either: $250k net AND 25% on cost (the usual bar is $250k OR 20%)
    "roc_min": 0.25,
    "stress_net_min": 0,              # risk: no loss in the stress case (values -10%, hard cost +$30/sf, permits +6 months, rates +1)
    "risk_flags": ["Steep slope or landslide", "Wetland or stream", "Flood zone", "Sewer available", "Zone not modelled"],
    "open_pct": 0.90,                 # open at 90% of the exception price (there is no 65% rule price to open at)
}

# Scope of a list to grade (owner, 2026-10-27): the target ZIPs (TARGET_ZIPS below, or the run's own list), NR zoning, 7,000 sf
# (CRITERIA lot_min_sf) up to 1 acre, no waterfront, one single-family house or a vacant single-family lot, a house the work can add value
# to, likely price up to CRITERIA max_likely_price, none of the screen's critical-area stops. Corner, alley and long-held owners are
# preferences, not scope.
SCOPE = {
    "lot_max_sf": 43_560,
    "built_before": 2016,             # a newer house has no work to add value to
    "house_sf_max": 3_500,
}

# SOP 3 cost library: starting values from the Oct 2026 studies (15308 5th Ave NE, 11701 23rd Ave NE, nine lots).
# Replace with builder bids each quarter (SOP 6); change the SOP 3 table in the doc at the same time.
COSTS = {
    "closing": 0.01,                                     # buyer's closing and title
    "rehab_sf": {1: 120, 2: 95, 3: 65, 4: 30, 5: 15},    # $/sf of living area by Assessor condition (poor ... very good)
    "rehab_min": 35_000, "rehab_pre1940": 1.10, "oil_tank": 22_000, "rehab_months": 4,
    "site": 80_000, "site_per_home": 18_000, "demolition": 35_000,
    "design_per_home": 22_000, "misc_per_home": 6_000, "studies": 30_000, "legal": 12_000,   # studies = survey, geotech, arborist
    "plat": {"short": 45_000, "unit_lot": 35_000}, "plat_per_lot": 15_000,
    "cottage": dict(sf=900, hard_sf=340, soft=75_000),
    "hard_contingency": 0.07, "soft_contingency": 0.10,
    "builders_risk": 0.004,                              # of hard cost
    "tax": 0.009,                                        # property tax, share of value per year
    "sale_commission": 0.045, "sale_closing": 0.01,      # plus Washington's graduated excise tax and the 0.5% local tax
    "vacancy": 0.05, "upkeep": 0.07, "management": 0.08,
    "insurance_yr": {"house": 2_000, "townhome": 1_200, "cottage": 900},
    "points": 0.02,
    "spread": {"construction_over_prime": 0.03, "dscr_over_30y": 0.0075, "owner_over_30y": 0.001},
    "owner_down": 0.05, "pmi": 0.006,
    "months": {"design": 3, "build": 12, "sale": 3},
    "city": {"Seattle": dict(permit=18_000, utility=26_000, street=(70_000, 150_000), permit_months=12),
             "Shoreline": dict(permit=12_000, utility=32_000, street=(60_000, 60_000), permit_months=14)},
}

# SOP 4 offer menu defaults. The structures are priced so your profit matches the clean offer; these set the terms.
OFFER = {
    "clean_close_days": 30, "feasibility_days": 21, "earnest_pct": 0.02, "title_object_days": 10,   # contracts (SOP 5): earnest refundable until feasibility ends
    "note_close_days": 45,                                         # B: time for the attorney to draw the note and deed of trust
    "note_down": 0.10, "note_rate": 0.06, "note_release": 1.10,   # seller carry: 10% down, 6% interest-only, lots released at 110% of their share
    "option_fee": 0.02, "option_extensions": 2, "option_extension_fee": 10_000, "option_extension_days": 90,
    "option_close_days": 30,                                       # C: close within 30 days after the plat records
    "seller_closing": 0.005,                                       # seller's escrow and owner's title policy, direct sale (no commission)
}

# the ZIPs the deal system hunts in (owner, 2026-10-26; 98115 added the same day); the kc/ target-list and site-fit scripts default to the same list
TARGET_ZIPS = ("98155", "98133", "98177", "98125", "98117", "98103", "98105", "98195", "98112", "98102", "98109", "98119", "98199", "98115")

# sale price / 2026 assessed value, median of arm's-length sales since Jan 2025 (kc_target_score.py, Oct 2026)
ZIP_SALE_RATIO = {"98102": 1.061, "98103": 1.09, "98105": 1.063, "98109": 1.068, "98112": 1.121, "98117": 1.088, "98119": 1.109,
                  "98125": 1.067, "98133": 1.054, "98155": 1.071, "98177": 1.115, "98199": 1.112, "98115": 1.108}
SALE_RATIO_DEFAULT = 1.084
try:    # the weekly refresh (kc/kc_refresh.py) rescores the target list and writes its new ratios here, so screens and the map agree
    ZIP_SALE_RATIO = {**ZIP_SALE_RATIO, **json.load(open(os.path.join(HUB, "zip_ratio.json"), encoding="utf-8"))["ratio"]}
except (OSError, ValueError, KeyError, TypeError):
    pass

# HUD Small Area Fair Market Rents by ZIP and bedrooms: the rent floor check in SOP 2. Add a ZIP when a study needs it.
# FY2027 (effective Oct 1, 2026), read from fairmarketrentmap.com, which republishes HUD's table; confirm at huduser.gov before a lender package.
HUD_SAFMR = {
    "98155": {0: 2110, 1: 2200, 2: 2570, 3: 3350, 4: 3990}, "98133": {0: 2120, 1: 2210, 2: 2580, 3: 3360, 4: 4000},
    "98177": {0: 2250, 1: 2340, 2: 2740, 3: 3570, 4: 4250}, "98125": {0: 2170, 1: 2260, 2: 2640, 3: 3440, 4: 4100},
    "98117": {0: 2280, 1: 2380, 2: 2780, 3: 3620, 4: 4310}, "98103": {0: 2460, 1: 2570, 2: 3000, 3: 3910, 4: 4650},
    "98105": {0: 2300, 1: 2390, 2: 2800, 3: 3650, 4: 4340}, "98195": {0: 2290, 1: 2380, 2: 2790, 3: 3640, 4: 4330},
    "98112": {0: 2170, 1: 2260, 2: 2640, 3: 3440, 4: 4100}, "98102": {0: 2490, 1: 2590, 2: 3030, 3: 3950, 4: 4700},
    "98109": {0: 2850, 1: 2970, 2: 3470, 3: 4520, 4: 5380}, "98119": {0: 2250, 1: 2340, 2: 2740, 3: 3570, 4: 4250},
    "98199": {0: 2470, 1: 2570, 2: 3010, 3: 3920, 4: 4670}, "98115": {0: 2420, 1: 2520, 2: 2950, 3: 3850, 4: 4580},
}
HUD_SAFMR_SOURCE = "HUD FY2027 Small Area FMR (via https://fairmarketrentmap.com/zip/<zip>)"

SEA = "https://services.arcgis.com/ZOyb2t4B0UYuYNYH/arcgis/rest/services/"
SHO = "https://gis.shorelinewa.gov/server/rest/services/"
KCG = "https://gismaps.kingcounty.gov/arcgis/rest/services/"
FEMA = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28"
DEM = "https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/getSamples"

# kind: zone  = zones touching the lot, with the share of the lot in each
#       area  = share of the lot covered (critical areas, walksheds, easements)
#       near  = features within near_m metres of the lot: count + closest distance
#       crowns = 2021 tree crowns over the lot (height, spread)
#       small_rings = the service draws the areas as small rings inside one region-wide ring; read only the small ones
L = lambda key, group, label, city, url, kind, fields="", near_m=0, **kw: dict(key=key, group=group, label=label, city=city, url=url, kind=kind,
                                                                               fields=fields, near_m=near_m, **kw)
LAYERS = [
    # ---------- Seattle ----------
    L("sea_zoning", "zoning", "Zoning (Seattle)", "Seattle", SEA + "Current_Land_Use_Zoning_Detail_2/FeatureServer/0", "zone", "ZONING,CLASS_DESC,MHA,OVERLAY,HISTORIC,SHORELINE"),
    L("sea_village", "zoning", "Urban center / village", "Seattle", SEA + "Urban_Centers_and_Villages_Growth_Monitoring/FeatureServer/0", "area", "UV_NAME,TYPE_NAME"),
    L("sea_steep", "critical", "Steep slope (ECA)", "Seattle", SEA + "Environmentally_Critical_Areas_Steep_Slope/FeatureServer/9", "area"),
    L("sea_pslide", "critical", "Potential slide area (ECA)", "Seattle", SEA + "Environmentally_Critical_Areas_Potential_Slide_Areas/FeatureServer/7", "area"),
    L("sea_kslide", "critical", "Known slide, affected property (ECA)", "Seattle", SEA + "Environmentally_Critical_Areas_Known_Slides/FeatureServer/1", "area", "YEAR_"),
    L("sea_wetland", "critical", "Wetland (ECA)", "Seattle", SEA + "Environmentally_Critical_Areas_Wetlands/FeatureServer/10", "area", "CATEGORY"),
    L("sea_riparian", "critical", "Riparian corridor (ECA)", "Seattle", SEA + "Environmentally_Critical_Areas_Riparian_Corridors/FeatureServer/8", "area"),
    L("sea_flood", "critical", "Flood-prone area (ECA)", "Seattle", SEA + "ECA_Flood_Prone_Areas/FeatureServer/0", "area"),
    L("sea_liquefaction", "critical", "Liquefaction-prone area (ECA)", "Seattle", SEA + "ECA_Liquefaction_Prone_Areas/FeatureServer/5", "area"),
    L("sea_peat", "critical", "Peat settlement-prone area (ECA)", "Seattle", SEA + "ECA_Peat_Settlement_Prone_Areas/FeatureServer/6", "area"),
    L("sea_mts", "transit", "Major transit stop, half-mile walkshed", "Seattle", SEA + "Major_Transit_Stop_Half_Mile_Walksheds/FeatureServer/0", "area", "TRANSITSTOPTYPE,DISTANCE"),
    L("sea_hb1110", "transit", "HB 1110 major transit area", "Seattle", SEA + "HB_1110_major_transit_half_mile/FeatureServer/0", "area", "Name,ToBreak"),
    L("sea_fts", "transit", "Frequent transit service area", "Seattle", SEA + "Frequent_Transit_Service_Area/FeatureServer/0", "area"),
    L("sea_crowns", "trees", "Tree crowns (2021 LiDAR)", "Seattle", SEA + "TreeCrowns_2021_Seattle/FeatureServer/0", "crowns", "Hgt_Q98,Radius,Type"),
    L("sea_protected", "trees", "Trees recorded in permits", "Seattle", SEA + "SDCI_Protected_Trees/FeatureServer/7", "near", "COMMON_NAME,DSH,EXCEPTIONAL,STATUS", 3),
    L("sea_street_trees", "trees", "Street trees (SDOT)", "Seattle", SEA + "SDOT_Trees_(Active)/FeatureServer/0", "near", "BOTANICAL_NAME,CONDITION", 8),
    L("sea_sewer", "utilities", "Sewer / drainage mains", "Seattle", SEA + "SPU_DWW_Mainlines_External/FeatureServer/10", "near", "MNL_FEATYPE_TEXT", 60),
    L("sea_water", "utilities", "Water mains", "Seattle", SEA + "SPU_Water_Mains_and_Services/FeatureServer/1", "near", "DIAMETER,MTRL_DESC", 60),
    L("sea_streets", "access", "Street frontage", "Seattle", SEA + "Street_Network_Database_SND/FeatureServer/0", "near",
      "ARTERIAL_CODE,ST_CODE,SEGMENT_TYPE,ORD_PRE_DIR,ORD_STREET_NAME,ORD_STREET_TYPE,ORD_SUF_DIR", 22),
    L("sea_schools", "access", "Public school within 500 ft", "Seattle", SEA + "Public_School_Parcels/FeatureServer/55", "near", "school_name", 152),
    # ---------- Shoreline ----------
    L("sho_zoning", "zoning", "Zoning (Shoreline)", "Shoreline", SHO + "PublicFacing/PropertyInformation/MapServer/15", "zone", "CURR_ZONE,Zoning_description"),
    L("sho_slope", "critical", "Slope hazard", "Shoreline", SHO + "PublicFacing/PropertyInformation/MapServer/19", "area", "Feature,RiskFactor"),
    L("sho_erosion", "critical", "Erosion hazard soils", "Shoreline", SHO + "PublicFacing/PropertyInformation/MapServer/9", "area"),
    L("sho_wetland", "critical", "Wetland", "Shoreline", SHO + "PublicFacing/PropertyInformation/MapServer/7", "area"),
    L("sho_wetland_buf", "critical", "Wetland buffer", "Shoreline", SHO + "PublicFacing/PropertyInformation/MapServer/8", "area"),
    L("sho_stream_buf", "critical", "Stream buffer", "Shoreline", SHO + "PublicFacing/PropertyInformation/MapServer/6", "area"),
    L("sho_flood", "critical", "Flood hazard area", "Shoreline", SHO + "PublicFacing/PropertyInformation/MapServer/11", "area", small_rings=True),
    L("sho_easement", "title", "Recorded easement or covenant", "Shoreline", SHO + "PublicFacing/PropertyInformation/MapServer/54", "area", "TYPE,RECORDED_SQF,KC_RECORD"),
    L("sho_trees", "trees", "City trees", "Shoreline", SHO + "BaseLayers/Trees/MapServer/0", "near", "Common_Nm,DBH1,Status", 8),
    L("sho_sewer", "utilities", "Sewer gravity mains", "Shoreline", SHO + "PublicFacing/CityUtilities/MapServer/41", "near", "NOM_INTDIAM,MATERIAL", 60),
    L("sho_streets", "access", "Street frontage", "Shoreline", SHO + "PublicFacing/PropertyInformation/MapServer/3", "near",
      "STREETCLASS,SpeedMPH,PRE_DIR,STREET_NAM,STREET_TYP,SUF_DIR", 22),
    L("sho_stops", "transit", "Metro bus stops within 1/4 mile", "Shoreline", SHO + "BaseLayers/Transit/MapServer/155", "near", "", 402),
    # ---------- King County (every city) ----------
    L("kc_landslide", "critical", "Potential landslide hazard (KC 2016)", "*", KCG + "Environment/KingCo_SensitiveAreas/MapServer/1", "area"),
    L("kc_steep", "critical", "Potential steep slope hazard (KC 2016)", "*", KCG + "Environment/KingCo_SensitiveAreas/MapServer/4", "area"),
    L("kc_erosion", "critical", "Erosion hazard (KC)", "*", KCG + "Environment/KingCo_SensitiveAreas/MapServer/7", "area"),
    L("kc_seismic", "critical", "Seismic hazard (KC)", "*", KCG + "Environment/KingCo_SensitiveAreas/MapServer/8", "area"),
    L("kc_wetland", "critical", "Wetland (National Wetland Inventory 2024)", "*", KCG + "Environment/KingCo_SensitiveAreas/MapServer/22", "area"),
    L("kc_title_notice", "title", "Sensitive-area notice on title (KC)", "*", KCG + "Environment/KingCo_SensitiveAreas/MapServer/12", "area"),
    L("kc_stream", "critical", "Stream within 50 m (KC)", "*", KCG + "Environment/KingCo_SensitiveAreas/MapServer/21", "near", "", 50),
    L("fema_flood", "critical", "FEMA flood zone", "*", FEMA, "zone", "FLD_ZONE,ZONE_SUBTY"),
    L("link", "transit", "Link light rail station", "*", SEA + "Sound_Transit_Link_Light_Station_Point/FeatureServer/0", "near", "NAME,STATUS", 3200),
]
