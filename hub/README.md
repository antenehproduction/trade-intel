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
- `data/hub/zillow/<pin>_subject.json`: `{"pulled", "source", "rent_zestimate", "zestimate", "zestimate_low", "zestimate_high"}` (Zillow gives
  no Zestimate for vacant land)

The pulls are dated; redo them when a study is more than a month old (SOP 6).

**Market value** (`market_value` in `comps.py`) is the median of the screen's estimate (assessed value × ZIP sale ratio), the comps' as-is value
(the land comps on a vacant lot) and the Zestimate, whichever exist. No one source is trusted alone: the assessor lags, the as-is grid misses
slope and traffic, the Zestimate misses what the land allows. The offer memo, the pipeline's next step and the grades all use it.

## Screening the whole target list

```
python -m hub.batch_screen                     # every lot that qualifies at market or at up to 15% off
python -m hub.batch_screen --tiers all         # every tier except Fails
```

Writes `data/hub/screens/batch-<date>.csv` and `.md`: each lot's call (Pursue, Pursue with terms, Watch, Reject) and why.
The target list scores lots from Assessor fields; the screen adds the city's critical-area maps, FEMA, slope and trees, so run it before contacting owners.

## Grading a whole list

```
python -m hub.desk_grade data/hub/grades/inputs/nr-sheet.csv                 # scope and desk grades for every lot (minutes)
python -m hub.desk_grade data/hub/grades/inputs/nr-sheet.csv --study 0.80    # then the full study for the best (an hour or two)
python -m hub.desk_grade list.csv --zips 98125,98133 --name lake-city         # other ZIPs than config TARGET_ZIPS
```

Any CSV with a `PIN` column (a Google Sheet download works; a `ZIP` column is used when present). Three steps:

1. **Scope** (`SCOPE` in `config.py`): the target ZIPs, NR zoning, 7,000 sf up to 1 acre, no waterfront (the Assessor's waterfront and
   shoreland fields, and houseboats), one single-family house or a vacant single-family lot, a house built before 2016 and up to 3,500 sf,
   likely price up to $1.5M, and none of the screen's critical-area stops. The critical areas are checked for every lot at once from one
   download of each map (Seattle's steep slope, slide, wetland and riparian layers, King County's, FEMA A and V zones; cached 90 days),
   because the Assessor's own hazard fields are empty. Lots outside the scope go to `<name>_out_of_scope.csv` with the rule they break.
2. **Desk grade** for every lot in scope: the target list's model (renovate, renovate plus a backyard cottage, keep the house and sell a
   lot) against a market value that is the middle of the assessed estimate and nearby sales, graded on the pipeline's bands. It is a sieve:
   it runs low on the best lots and high on big split lots.
3. **Full study** (`--study`) for every lot whose offer B or C reaches that share of market value, plus the vacant and thin-comps lots:
   screen, comps, underwriting and offer menu, and the pipeline's grade replaces the desk one. In October 2026 every fully studied lot
   that graded A to C sat at 83% or more on the desk, every D at 77% or less, hence 0.80. Lots that grade A, B or C join the pipeline;
   D lots stay in the grades file only, so the board is not flooded.

Writes `data/hub/grades/<name>.csv` (every graded lot, best first, with the desk and final grade, the reason, plan, prices, corner,
alley, house cover, bus and school distance and the next step), `<name>_out_of_scope.csv` and `<name>.md` (the summary).

## Underwriting (Phase 3, SOP 3)

```
python -m hub.underwrite 2826049121                    # at the screen's likely price
python -m hub.underwrite 2826049121 --price 900000
```

Needs the lot's screen and comps. Costs eight strategies with one cost library (`COSTS` in `config.py`):
renovate and sell; renovate and rent (BRRRR); house hack with a backyard cottage; split and sell; split, sell the lots and keep the house;
build to sell keeping the house; build to sell on a cleared lot; build to rent. A vacant lot gets only the plans that need no house: split
and sell all the lots, and build to sell (no demolition, no interim rent). Each runs base (hired builder), owner-builder and stress
(values -10%, hard cost +$30/sf, permits +6 months, rates +1 point). Writes `data/hub/underwrite/<pin>.json` and `.md` with:

- net profit, profit on cost, your cash in and months for sales; cash flow, debt-service cover, cash left in and the keeper test for rentals;
- the most you can pay under the 70% and 65% rules, at 20% on cost and at the $250k net target, and the ceiling (the lower of the 70% rule
  and 20% on cost: 20% is required, $250k is a target, not a bar; owner, 2026-11-01; `profit_net_required` in `CRITERIA` makes it a bar again);
- once `hub.structure` has priced the offer menu, offers A, B and C, each underwritten at its own price with its own financing (B's seller
  note, C's option with no land carry before closing), so B and C can sit above the hard-money ceiling and still meet the bars;
- every cost line, and a sensitivity grid of purchase price against finished values plus hard cost ±$30/sf.

**New-build exception to the 70% rule** (`BUILD_EXCEPTION` in `config.py`; owner, 2026-10-27). Build costs alone often pass 70% of resale,
so a build-to-sell plan may skip the 70% rule, but only when all three tests hold:

- **Location:** new townhomes nearby resell at $550/sf or more, or a Link station is within half a mile;
- **Higher margin:** at the price, $250k net **and** 25% on cost (the usual bar is 20% on cost);
- **Less development risk:** no loss in the stress case, and no slope, wetland, flood, missing-sewer or unmodelled-zone flag.

The exception price is the highest that keeps all three (open at 90% of it). The underwriting lists the tests for every build plan; the
offer memo says when the ceiling is an exception, and the pipeline holds the deal until you put it in the Close bucket.

Construction loans follow the criteria (90% of cost, capped at 85% of finished value) at prime + 3 points with 2 points of fees; hold loans
are 75% of value at 1.30 debt-service cover, never refinancing out more than the debt plus your own cash. Rates come from FRED on the day.
Sale costs include Washington's graduated excise tax plus the 0.5% local tax, on top of 4.5% commission and 1% escrow.

## Deal structuring (Phase 4, SOP 4)

```
python -m hub.structure 2826049121                         # the best sale strategy from the underwriting
python -m hub.structure 2826049121 --strategy split_sell
```

Needs the lot's screen, comps and underwriting. Writes the deal record `data/hub/deals/<pin>.json` and the offer memo `<pin>.md`:

- **Seller profile** from public records only: every recorded transfer (date, price, deed type, reason; never names or mailing addresses),
  years held, what the records say about a loan, and neutral signs such as long tenure, an estate transfer or deferred upkeep.
- **Ceiling**: the lower of the 70% rule and 20% on cost; open at the 65% rule.
- **Offer menu**: A clean price, fast close; B seller carries a note (10% down, interest-only, lots released at 110%); C option to buy, closing
  when the plat records. B and C cost you less to carry, so each is priced to earn exactly what A earns at the same step; the seller picks speed or price.
  Each shows what the seller nets at closing and in total, after excise tax and their closing costs.
- **Capital stack** table, PSA contingencies, and the Washington rules to respect (RCW 61.34, 61.30, 64.06; option memorandum).

Terms live in `OFFER` in `config.py`.

## Loan broker

```
python -m hub.loans 2826049121
```

Or ask Claude to run the `loan-broker` agent (`.claude/agents/loan-broker.md`), which runs this, searches for current Washington lenders and
refreshes the product library. Needs the lot's deal record. Writes `data/hub/loans/<pin>.json` and `.md`:

- every product in `hub/loan_products.json` (bridge / fix-and-flip, fix-to-rent then DSCR, ground-up, bank spec construction, bank land / short-plat,
  Fannie HomeStyle, Freddie CHOICERenovation, FHA 203(k) Standard and Limited, VA renovation, private money) tested against each offer:
  A (clean close), B (what you fund behind the seller's note), C (what funds the closing when the plat records);
- for each: works / works if / no, the loan, rate, points and fees, your cash in, financing cost and net profit, and the reason it fails or the conditions to clear
  (credit score, track record, LLC, lot releases, term, close time, owner occupancy, loan limits, renovation caps);
- the owner-occupant path (live in the house during the plat with a renovation mortgage) and the best loan for every other strategy;
- lenders found by the agent (`data/hub/loans/<pin>_lenders.json`: published terms, URL, date, licence), and the questions to ask each.

Your borrower profile, `data/hub/borrower.json` (all optional; unknowns become conditions):
`{"fico": 740, "completed_projects": 1, "cash": 200000, "will_occupy": false, "first_time_buyer": false, "veteran": false, "llc": true}`.
Never put an SSN, account numbers or credit reports there. Terms are typical published terms, not quotes.

## Contracts library (Phase 5, SOP 5)

```
python -m hub.contracts 2826049121                              # opening prices, mutual acceptance a week from today
python -m hub.contracts 2826049121 --step max --accept 2026-11-09
```

Needs the lot's screen, underwriting and deal record; uses the loan memo when there is one. Writes to `data/hub/contracts/`:

- `<pin>.md`, the offer package: the menu with the seller's money at signing, at closing and in total; the documents each offer needs and where each
  comes from (NWMLS forms through a broker, or the attorney); a term sheet for A, B and C filled in from the deal (price, earnest money, feasibility,
  inspection, title, Form 17, financing, closing; B's note, release schedule per lot, junior lien and seller protections; C's option fee, term,
  extensions, exercise, plat consent and memorandum); the dated calendar; the SOP 5 due-diligence table with what the screen already shows;
  the closing checklist; questions for your attorney; and the Washington rules behind each term, with links;
- `<pin>_loi.md`, a letter of intent offering the menu, addressed to the owner with no names filled in;
- `<pin>.json`, everything above.

The documents, clause bank, checklists and rules live in `hub/contract_library.json`, each rule with the page read and the date. Contract terms
(earnest money, title review days, B's closing time, C's extensions and closing) are in `OFFER` in `config.py`.
This is term language for a Washington real estate attorney to draft from, not contract text or legal advice: nothing is signed until the attorney
has reviewed it, and no contingency is waived until its checklist line is done.

## Pipeline (Phase 6)

One deal record per lot, from lead to closing, in `data/hub/pipeline/<pin>.json`: source, why it came up, stage, screen call, grade and
strategy tags, follow-up date, the offer signed, history, tasks and documents.

```
python -m hub.pipeline add 2826049121 --source "target list" --why "corner NR lot"   # SOP 1: log a lead (screens it if needed)
python -m hub.pipeline decide 2826049121 watch --follow 2026-12-01 --reason "needs 15-25% off"   # pursue, watch or reject
python -m hub.pipeline mark 2826049121 --grade B --bucket review --tag split --untag flip   # your grade, bucket and tags (--grade auto)
python -m hub.pipeline stage 2826049121 negotiating --note "owner likes C"
python -m hub.pipeline stage 2826049121 "under contract" --offer C --accept 2026-11-03    # adds every deadline and due-diligence item as a task
python -m hub.pipeline stage 2826049121 closing                                            # adds the closing checklist
python -m hub.pipeline task 2826049121 "Book the SDCI coaching session" --due 2026-11-05
python -m hub.pipeline done 2826049121 3
python -m hub.pipeline doc 2826049121 "title commitment" "C:/deals/2201/title.pdf"
python -m hub.pipeline import king-county-deals-2026-10-27.csv    # the map's "My deals" or "Not interested" CSV
python -m hub.pipeline import data/hub/screens/batch-2026-10-26.csv --calls "Pursue,Pursue with terms"
python -m hub.pipeline screen                                   # screen every lead that has no screen card yet (SOP 1)
python -m hub.pipeline show 2826049121
python -m hub.pipeline board
```

- **Stages:** lead, screened, study, offer, negotiating, under contract, closing, owned; and watch, not interested, lost. A record moves
  forward on its own as the screen, comps, underwriting and offer memo appear; negotiating and later are your calls.
- **Next step:** every record says what to do next and the command for it: the next SOP step, a refresh when a study is over a month
  old (SOP 6), "watch it" when the best offer is under 85% of market value, "reject or watch" when no plan clears the profit bars or the
  lot sold in the last two years, "put it in Close" when the price is a new-build exception, or the earliest open task once under contract. If feasibility ends within 3 days with due-diligence
  items open, it warns you not to waive (SOP 5).
- **Grades:** every studied deal gets the rubric's grade (`GRADING` in `config.py`). **A** offer A (cash) reaches 85% of market value;
  **B** offer B or C does; **C** the best offer reaches 70%; **D** below that, no plan clears the bars, a sale in the last two years, or a
  hard stop from the screen. One letter off when the market values disagree by more than 35% of their median. The reason is written on
  the record. Your own grade (`mark --grade`, the board, `decide --grade` or the map) always wins; `--grade auto` hands it back.
- **Buckets** are your own sorting, separate from the stage: **Close** (work it to a signed deal), **Review** (needs your look before the next
  step), **On hold** (parked until you move it). **Tags** are the map's strategy tags (BRRRR, split, seller financing ...).
- **Map lists:** the map's saved deals bring their grade, tags and note; its Not-interested list marks lots not interested, unless the deal
  is already further along. A pull of the map's private store (JSON, `{"p": {pin: entry}}`) imports the same way; Claude can pull it for you
  and saves it under `data/hub/pipeline/imports/`.
- **Local board:** `python -m hub.board_server`, then open http://127.0.0.1:8770. It rebuilds from the deal records every time you load or
  press Rebuild, so it is always current; each lot opens its record and the hub's documents (screen card through letter of intent). In
  the deal list you set each deal's grade, bucket and tags, saved to its record at once, and filter by stage, bucket, grade and tag (the
  page remembers your filters in this browser). It listens on this computer only, accepts changes only from its own page, uploads
  nothing, and shows your notes. Stop it with Ctrl+C. In the Claude desktop app it is the `deal-board` preview.
  Each comps page links every category (house as-is, renovated, new house, townhome, cottage, land) to a map at `/map/<pin>?p=<category>`:
  the subject, the numbered comps from that table, the live listings (L) and rentals (R), distance rings from the subject, and for each
  comp its distance to the subject and to the nearest other comp. Comps within about 160 ft share one marker. The map tiles come from
  OpenStreetMap, so the map needs the internet.
- **claude.ai board:** `board` refreshes every record and writes `board.md` and `board.json`, plus `board_deals.json` and `board_due.csv` for the
  Deal Pipeline page on claude.ai (https://claude.ai/artifact/SezhBboiZcPLiCDg33xU1F). After a run, ask Claude to refresh the board: it
  uploads the two files and updates the page's sources. The page shows stages, the screen call, plan, ceiling, net, next step, due dates
  and flags; your notes and typed reasons stay in the kit.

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
| `batch_screen.py` | Screens every qualifying lot on the target list |
| `desk_grade.py` | Grades a whole list of lots: scope, a desk grade for every lot, the full study for the best |
| `underwrite.py` | Pro forma for eight strategies, three cases, the most you can pay, sensitivity (SOP 3) |
| `structure.py` | Seller profile, ceiling, offer menu with seller nets, deal record (SOP 4) |
| `loans.py`, `loan_products.json` | Loan broker: tests every loan product against each offer; the product library with sources |
| `contracts.py`, `contract_library.json` | Offer package and letter of intent per deal; the documents, clause bank, checklists and Washington rules (SOP 5) |
| `pipeline.py` | Deal records from lead to closing: stages, decisions, tasks, documents, next step; map and batch imports; the board |
| `board_server.py` | The pipeline board in your own browser (127.0.0.1:8770), with each deal's record and documents |
| `js_parity.py`, `js_parity_run.js` | Checks ArchDraw's `lib/underwrite.js` (the underwriting in JavaScript, for the map) against this Python on every lot with an offer: `python -m hub.js_parity --archdraw <ArchDraw repo>` (needs node). Run it after any change to `underwrite.py`, `structure.py`'s menu or the costs in `config.py`, and port the change. `--fixture <file>` writes the small anonymised fixture ArchDraw's own test uses |
| `js_comps_data.py`, `js_comps_parity.py`, `js_comps_run.js` | The comps in JavaScript for the map: `python -m hub.js_comps_data <dir>` packs the sales, the Assessor facts for the target ZIPs, the studied lots' comps and the HUD rents; `python -m hub.js_comps_parity --archdraw <ArchDraw repo>` runs ArchDraw's `lib/comps.js` on every studied lot and compares it with `data/hub/comps` (`--pins` for a few). Rerun both after a change to `comps.py` or a new `sales.pkl` |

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
