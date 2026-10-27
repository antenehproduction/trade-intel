# Deal system data hub (Phase 1)

One command answers SOP 1 (screen) for any King County lot: every public constraint that touches the lot,
how many homes the zone allows, the never-buy checks, quick numbers and a call
(Pursue, Pursue with terms, Watch, Study or Reject).

The criteria come from the Deal System Plan & SOP (https://claude.ai/artifact/YVYu7RHbry5cQi9eF6G1Ck).
If you change a number, change the doc first, then `hub/config.py`.

## Run

From the kit folder, after `kc/README.md` steps 1-2 (county parcels) and 26-27 (target list):

```
python -m hub.screen 2826049121
python -m hub.screen "2201 NE 120th St"
```

The command writes `data/hub/screens/<pin>.json` (everything) and `<pin>.md` (the screen card), then prints the card.
`python -m hub.rates` prints today's FRED rates.

## Comps (Phase 2, SOP 2)

```
python -m hub.sales_build                      # once a month, after the Assessor download (about 30 seconds)
python -m hub.comps 2826049121                 # every product: house as-is, renovated, new house, new townhome, cottage, land
python -m hub.comps 2826049121 --product townhome --sf 1600 --beds 3 --baths 2.5
```

`sales_build` turns the Assessor extracts into `data/hub/sales.pkl`: every arm's-length sale in King County since July 2023
(one parcel, warranty deed, no related-party, bank, auction or other non-market warning), with the lot and building facts,
plus `areas.pkl` (the Assessor neighborhood of every parcel). Teardowns and vacant lots are kept as land sales.

`comps` writes `data/hub/comps/<pin>.json` and `<pin>.md`. For each product it:

1. pulls sales of the same product within 1 mile and 18 months, size within 25%; widens to 1.5 miles, then 24 months, then further, and says so;
2. adjusts each comp with rates fitted on the market (size, lot, age, condition, grade, rooms, garage, view, noise, month of sale)
   and a location term per Assessor neighborhood, fitted on all house sales within 3 miles;
3. reports base = median adjusted value, low / high = 25th / 75th percentiles, and flags comps more than 20% from the median or adjusted more than 25%;
4. adds the live market and rents from the Zillow pulls below, and the HUD fair-market rent as the floor.

New homes are valued at the local standard (the grade, rooms and garage of new homes of that size sold nearby) unless you pass `--beds`, `--baths` or `--sf`.

**Zillow pulls (done by Claude through the Zillow connector for each study).** Save the results as:

- `data/hub/zillow/<pin>_listings.json`: for-sale houses and townhomes within 1 mile; `{"pulled", "source", "cols": [addr, type, price, beds, baths, sf, lot_sf, lat, lng, zpid], "rows": [...]}`
- `data/hub/zillow/<pin>_rentals.json`: for-rent houses and townhomes within 1 mile; `{"pulled", "source", "rows": [{addr, type, rent, beds, baths, sf, lat, lng, url}]}`
- `data/hub/zillow/<pin>_subject.json`: `{"pulled", "source", "rent_zestimate"}`

The pulls are dated; redo them when a study is more than a month old (SOP 6).

## Files

| File | What it does |
| --- | --- |
| `config.py` | Investment criteria, ZIP sale ratios, and the registry of public map layers (URL, city, what to measure, allowed fields) |
| `gis.py` | Finds the lot, asks each layer what touches it, measures share of lot / distance / trees; slope from USGS 3DEP |
| `rules.py` | Homes allowed by zone: Seattle NR (2026), Shoreline MUR, HB 1110 floor elsewhere |
| `rates.py` | Mortgage, prime and SOFR rates from FRED (no key needed) |
| `screen.py` | Puts it together: never-buy checks, quick numbers, the call, the card |
| `sales_build.py` | Builds the comps store from the Assessor extracts |
| `comps.py` | Sales, rent and land comp grids with market-fitted adjustments (SOP 2) |

## Data sources (all public, no login)

- Seattle GIS (zoning, critical areas, transit walksheds, 2021 LiDAR tree crowns, SPU sewer and water, streets, schools)
- Shoreline GIS (zoning, critical areas, recorded easements, trees, sewer, bus stops)
- King County sensitive areas; King County Assessor data from the target list
- FEMA flood map (NFHL), USGS 3DEP elevation, Sound Transit Link stations, FRED

## Rules the hub keeps

- Answers are cached in `data/hub/cache/` for 90 days, with a pause between calls, so re-runs cost the city servers nothing.
- Every layer has an allow-list of fields. Owner and taxpayer names are never read; Shoreline's easement layer
  is read for type and recording number only, never grantor or grantee.
- Keys for paid services (later phases) go in `.env` (copy `.env.example`); `.env` is never committed.
- A rule marked "confirm" is a floor or a guess: check the city code or ask at a pre-application meeting before relying on it.
