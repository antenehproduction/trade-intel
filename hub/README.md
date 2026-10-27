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

## Files

| File | What it does |
| --- | --- |
| `config.py` | Investment criteria, ZIP sale ratios, and the registry of public map layers (URL, city, what to measure, allowed fields) |
| `gis.py` | Finds the lot, asks each layer what touches it, measures share of lot / distance / trees; slope from USGS 3DEP |
| `rules.py` | Homes allowed by zone: Seattle NR (2026), Shoreline MUR, HB 1110 floor elsewhere |
| `rates.py` | Mortgage, prime and SOFR rates from FRED (no key needed) |
| `screen.py` | Puts it together: never-buy checks, quick numbers, the call, the card |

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
