# King County expansion

Countywide layer on top of the Shoreline pipeline. Run every command from the `trade-intel` folder.

| Step | Command | Output (data/kc/) |
|---|---|---|
| 1. Download Assessor extracts (monthly) | see below | `data/kc_assessor/csv/` |
| 2. Countywide new homes 2017+ | `python kc/kc_assessor.py` | `kc_newbuild.csv`, `kc_permits_new.csv`, `kc_builders.csv`, `kc_jurisdictions.csv` |
| 3. City permit feeds | `python kc/kc_cities.py [seattle] [bellevue]` | `city_projects_*.csv`, `city_trades_*.csv` |
| 4. Merge + score | `python kc/kc_build.py` | `kc_builders_scored.csv`, `kc_trades_scored.csv`, `kc_coverage.csv`, `King_County_Trade_Intel_2017-2026.xlsx` |
| Site lookup (any address) | `python kc/kc_site.py "123 Main St, Kent, WA" --radius-mi 0.75` | `sites/<address>.json`, `sites/<address>_comps.csv` |

Shoreline's eTRAKiT data (`data/permits.csv`, `data/trade_permits.csv`, `data/map_projects.json`) is merged automatically in step 4.

## Assessor download

Files come from `https://aqua.kingcounty.gov/extranet/assessor/`: `Permit.zip`, `Parcel.zip`, `Residential%20Building.zip`,
`Real%20Property%20Sales.zip`, `Lookup.zip` (about 240 MB zipped, 1.4 GB unzipped; keep `data/kc_assessor/` out of git).
The download is governed by RCW 42.56.070(9): lists of individuals may not be used for commercial purposes. The scripts
keep only business entities (LLC, Inc, builders) as sellers/contractors and never write individual owner or buyer names.

## Coverage tiers

- **A** (permit-level dates, review cycles, contractors, trade subs): Seattle, Bellevue, Shoreline.
- **B** (partial open data): SeaTac, Mercer Island (recent records only; adapters not written yet).
- **C** (Assessor only): every other city and unincorporated King County. New homes, permit numbers and dates,
  sale prices and the builder entity that sold each home are known; general contractor and trade subs are not.

## How builders are identified

The Assessor permit file rarely names contractors. For each home built 2017+, the first sale to a non-entity buyer is
found in the sales file; when the seller is a company, that company is recorded as the builder/developer. Common
affiliates are merged (for example SSHI LLC = D.R. Horton, KBHPNW = KB Home). Builders with 3+ homes get a 0-100 score:
volume 25, share of homes sold in the last 3 years 20, permit-to-sale speed 20, sale $/sf vs the same city and product 20,
number of cities 15.

## Grading and the map (added)

| Step | Command | Output |
|---|---|---|
| 5. Lot outlines + slope | `python kc/kc_geo.py` (resumable, ~45 min) | `data/kc/kc_geo.json` |
| 6. L&I license check | `python kc/kc_li.py` | `data/kc/li_contractors.csv`, `kc_li_match.csv` |
| 7. Grade projects + firms | `python kc/kc_grade.py` | `kc_projects.csv`, `kc_firms_graded.csv`, workbook |
| 8. County basemap (once) | `python kc/kc_basemap.py` | `data/kc/kc_base.json` |
| 9. Map page | `python kc/kc_make_template.py` then `python kc/kc_assemble_map.py <dir with kc_map_template.html> <leaflet.min.css>` | `shoreline-build-map.html` |

Grades use config.yaml scoring_weights (same as Shoreline). Metrics a jurisdiction does not publish are dropped and
their weight is spread over the remaining ones; `metrics_used` lists what each grade is based on. A >= 85, B 70-84,
C 55-69, D 40-54, F < 40; firms with fewer than 2 projects are not graded.

## Property cards (added)

| Step | Command | Output |
|---|---|---|
| 10. Per-parcel records | `python kc/kc_details.py` (needs `EXTR_RPAcct_NoName.csv` from Real Property Account.zip) | `data/kc/details/` |
| 11. Pack for publishing | `python kc/kc_pack_details.py` | `data/kc/details_packed/` (publish as `d/` next to the page) |
| 12. Template | `python kc/kc_make_template.py && python kc/kc_template_propcard.py` | `kc_map_template.html` with cards + exact-address search |

Cards cover every project parcel countywide plus every Shoreline parcel (about 59,000). Sales show prices and deed type
only; buyer and seller names are never written.

## Comparable sales (1-to-1) and saved homes

- `python kc/kc_comps.py` builds `comps.json` from every arm's-length residential sale since 2023-10 (warranty deed,
  sale reason none, single parcel, $100k+). Each comp carries product type (detached / townhome / duplex-to-4-plex /
  house + ADU), living area, lot, year built, stories, grade, beds and baths. Cards match the same product type first,
  then living area ±20%, lot ±35% (houses), built within 10 years, same story count, grade ±1, 1 mile, 24 months;
  the search widens in two steps only when fewer than 3 comps qualify.
- After `kc_assemble_map.py`, run `python kc/kc_apply_patch.py <page.html>` to keep the "Saved homes (Zillow)" layer
  that was added in another session.

## Drive for dollars (screenshot album)

Screenshots (Google Maps circles, handwritten numbers, Zillow/Redfin cards, Assessor pages) are downloaded to
`data/drive_for_dollars/img/` and read into a log, one line per screenshot: `NNN|KIND|address or location|note`
(KIND: LISTING, ADDRESS, SIGN, PIN, LEGAL, HAND, CIRCLE, AREA, DOT, NAV, DUP, SKIP).

| Step | Command | Output |
|---|---|---|
| 13. Resolve to parcels | `python kc/kc_d4d.py <d4d_notes.txt>` | `data/drive_for_dollars/d4d_sites.json` |
| 14. Property cards for them | re-run steps 10–11 (`kc_details.py` picks up the drive-for-dollars PINs) | `d/` cells |
| 15. Package | `python kc/kc_d4d_publish.py <artifact dir>` | `d/d4d.json`, `d4d/NNN.jpg`, workbook sheet "Drive for dollars", `d4d_sites.csv` |
| 16. Map layer | `python kc/kc_apply_patch.py <page.html> kc/d4d_patch.json` (after `fav_patch.json`; regenerate with `kc_d4d_patch.py`) | "Drive for dollars" box, layer and list |

- Explicit addresses and PINs go through `KingCo_ParcelAddress_locator` (returns the PIN). A match must contain every
  token of the typed street (number, direction, name, type) and be in the same or a neighbouring city, so "S 120th" never
  lands on "N 120th" and "1st Ave NE, Shoreline" never lands in Duvall.
- Partly legible handwriting is tried as an address and kept only on a 95+ parcel match: status "likely".
- Circled lots without an address become review pins at the nearest intersection, with the screenshot attached.
- Category (first that applies): Vacant land (no building, improvements < $25k) → Teardown / rebuild (land ≥ 80% of
  assessed value, improvements < $100k, or pre-1950 grade ≤ 6 under 1,300 sf) → Lot split / middle housing (residential
  zoning, house before 1990, lot ≥ 9,000 sf or ≥ 6,000 sf in multifamily zoning) → Fixer / value-add (Poor/Fair condition,
  2–4 units, apartments, commercial zoning, or pre-1965 grade ≤ 7). Other categories that also fit are listed.
- Assessor-page screenshots (PIN / LEGAL) are never published because they show owner names.

## Every King County parcel + plain-language search

| Step | Command | Output |
|---|---|---|
| 17. All parcels (address, ZIP, city, outline) | `python kc/kc_county_parcels.py` (resumable, ~10 min, 637k parcels) | `data/kc/county_parcels/` |
| 18. Cards + search index for all of them | `python kc/kc_county_details.py` (~30 min, staged on disk so memory stays low) | `data/kc/county_out/c/` (cards, 0.08° cells, gzip as base64 text) and `x/` (index) |
| 19. Map layer | `python kc/kc_county_patch.py <page>` then `python kc/kc_apply_patch.py <page> kc/county_patch.json` (after the fav and d4d patches) | countywide cards, lot lines, address search, "Find properties" |

Publish `county_out/c/` as `c/` and `county_out/x/` as `x/` next to the page. Each `.gz.txt` file is gzip stored as base64
text, because the artifact host serves only web file types (no `.gz`); the page decodes and unzips it. One publish sends at
most 64 MB and a version holds at most 512 files, so publish in batches. Declare the artifact capabilities `sample` (Ask
Claude) and `downloads` (CSV). These replace the old `d/<cell>.json` files; `d/d4d.json` stays.

- **Property cards** now exist for every parcel: facts, all buildings, every recorded sale (no names), permits, assessed
  value, site/hazard flags and 1-to-1 comps. Lot lines are clickable everywhere from zoom 16.
- **Address search** checks all 637k addresses (loaded once, ~25 MB).
- **Find properties** reads plain words into filters, for example "teardowns in Burien under $600k on 7,000+ sf lots",
  "lot split candidates zoned R-6 in Kent", "duplexes in poor condition in Seattle", "long-term owners near 15308 5th Ave NE".
  Understood: category (vacant, teardown, lot split, fixer: same rules as drive for dollars), property type, city, ZIP,
  zoning code, street, near an address / within N miles, lot and house size, acres, year built, beds, baths, units, grade,
  condition, assessed / land / improvement value, land share, last sale date and price, owned since, view, waterfront,
  slope, wetland, power lines, in map view, sort and top N. Each understood filter is a removable chip; words the reader
  did not use are listed, and "Ask Claude to read it" turns the wording into the same filters with the viewer's Claude.
  Public and tax-exempt parcels are left out unless asked for. Results go on the map (up to 4,000), in a list (300) and
  in a CSV of every match.

## Draw an area, my deals and not interested

| Step | Command | Output |
|---|---|---|
| 20. Map tools | `python kc/kc_deals_patch.py <page>` then `python kc/kc_apply_patch.py <page> kc/deals_patch.json` (after the county patch) | draw area, deals, not-interested list |

Declare the capabilities `sample`, `downloads`, `db` and `user`.

- **Draw area** (map, top left): drag to outline a shape. Every search is limited to the drawn shapes until the
  "Inside drawn area" chip or "Clear area" removes them. Draw again to add another shape.
- **Picking never zooms.** A result, marker, saved home or address opens its card and the map only pans if the parcel
  is off screen. The zoom changes only when you scroll or press a "Zoom to…" button.
- **Save as deal** on every property card: deal grade A–D, strategy tags (BRRRR, fix & flip, buy & hold, house hack,
  new build, teardown, lot split, middle housing, ADU, assemblage, seller financing, subject-to, no money down, lease
  option, wholesale; tags suggested from the county data are pre-ticked) and a note.
- **Not interested** on every card and as ✕ on each search result, with an optional reason. These parcels are left out
  of every search unless it says "including rejected".
- **My deals & not interested** box: filter by grade and tag, open, restore, CSV, "Show as search".
- **Search words:** "my saved deals", "grade A or B", strategy words (on saved deals), "rejected". Seller financing,
  subject-to and no-money-down words without "saved" mean long-term owners (no sale in 20 years).
- **Storage:** private to each viewer, in the artifact's database under `data/users/<id>/` (16 bucket documents). Outside
  claude.ai the lists fall back to the browser's storage.

## Folding cards

| Step | Command | Output |
|---|---|---|
| 21. Sidebar cards | `python kc/kc_cards_patch.py <page>` then `python kc/kc_apply_patch.py <page> kc/cards_patch.json` (after the deals patch) | folding cards + Cards chips |

The sidebar boxes are now cards: Find properties, My deals, Saved homes, Drive for dollars and Build-site filters (the
jurisdiction, grade, type, status, zone, terrain and year filters, moved into their own card).
- **Fold:** click a card's title to open or close it. All cards start closed. "Open all / Close all" folds every
  card that is shown.
- **Show or hide:** the **Cards** chips at the top hide or show each card, and **All cards** switches them all.
- A search opens Find properties.
- These choices are remembered in the browser.

## Everything on the map stays clickable

| Step | Command | Output |
|---|---|---|
| 22. Click fixes | `python kc/kc_clicks_patch.py <page>` then `python kc/kc_apply_patch.py <page> kc/clicks_patch.json` (after the cards patch) | clickable layers + overlap picker |

- **Layer stacking:** the map draws its layers on stacked canvases. The orange selection ring used to sit on top and
  swallow clicks, so after the first selection no build-site dot (for example a "Completed" site) could be picked.
  - A click that misses one canvas now passes to the canvas underneath.
  - The ring never takes clicks.
  - Find results draw above Zillow and drive-for-dollars markers.
- **Overlap picker:** a click where several things overlap opens a small list ("3 here · pick one"), so every result,
  site, saved home and spot can be opened at any zoom. The check uses each marker's full drawn shape and each dot's
  radius.
- **Card race:** a card that finishes loading after you opened another property no longer draws into the new card.

## Site-fit search (north Seattle + Shoreline ZIPs)

| Step | Command | Output |
|---|---|---|
| 23. Building outlines + stops | `python kc/kc_osm_fetch.py [ZIP ...]` (OpenStreetMap Overpass; resumable; rotates public mirrors and splits dense tiles that time out) | `data/kc/osm/` |
| 24. Site-fit facts | `python kc/kc_site_fit.py [ZIP ...]` (~10 min for 108k parcels) | `data/kc/county_out/s/` → publish as `s/` |
| 25. Map | `python kc/kc_fit_patch.py <page>` then `python kc/kc_apply_patch.py <page> kc/fit_patch.json` (after the clicks patch) | site-fit filters, ZIP outlines |

Defaults to 14 ZIPs: 98155 98133 98177 98125 98117 98103 98105 98195 98112 98102 98109 98119 98199 98115.

New filters, each understood in plain words:
- Lot coverage at most N%.
- House position with an open strip, ranked: to one side, else at the back, else at the front.
- Corner lot.
- Alley.
- At least N ft from school property.
- Near transit: within ¼ mi of a bus stop or ½ mi of a Link station.
- Flat: no Assessor topography, steep-slope or landslide flag.
- Condition, applied only if a house exists: poor to good, and not built in the last 10 years.
- Lot-split potential: lots at least twice the zone's minimum (NR1 9,600 / NR2 7,200 / NR3 5,000 sf) sort first.

Searches with ZIP codes draw the ZIP outlines. Cards and the CSV show the site-fit facts. Tree cover is not available yet.

How the facts are made:
- Rights of way are the gaps between parcels. A gap of 28 ft or less is an alley; 28–98 ft is a street.
- A corner lot has street frontage on two sides at 45–135°.
- Coverage and house position use OpenStreetMap outlines. Without an outline, coverage falls back to the Assessor's first
  floor + attached garage, marked as an estimate.

## Target list (70% rule)

| Step | Command | Output |
|---|---|---|
| 26. Gather | `python kc/kc_target_gather.py` (14 target ZIPs; ~2 min) | `data/kc/target/parcels.pkl`, `sales.pkl` |
| 27. Score | `python kc/kc_target_score.py` (after `kc_site_fit.py`) | `data/kc/target/targets.json`, `targets.csv` |
| 28. List + map data | `python kc/kc_target_page.py` | `target-list.html` (publish with `downloads`), `nr-target-list.csv`, `data/kc/county_out/t/targets.gz.txt` → publish as `t/` |
| 29. Map layer | `python kc/kc_target_patch.py <page>` then `python kc/kc_apply_patch.py <page> kc/target_patch.json` (after the fit patch) | Target list card + layer |

**Funnel:** NR zone → lot 7,000+ sf → one single-family house, built before 2016, up to 3,500 sf and 1 acre → no
arm's-length sale in 20+ years → corner or alley → likely price up to $1.5M.

**Max offer** = 70% × finished value − work, using the best of three plans:
- renovate;
- renovate + 900 sf cottage at $260/sf + $60k;
- short-plat and sell the vacant part, for lots of 10,000+ sf with a 45 ft+ open strip.

**Finished value** is the 40th-percentile $/sf of up to 8 renovated older houses of similar size sold since July 2024
within 1–1.5 mi, adjusted for lot size.

**Likely price** = 2026 assessed value × the ZIP's median sale-to-assessment ratio.

**Tiers:**
- qualifies at market: max offer ≥ likely price;
- qualifies at ≤15% off: max offer ≥ 85% of likely price;
- stretch: max offer ≥ 75% of likely price;
- fails: below that.

**On the map:** diamonds colored by tier and a folding card with the best lots first. Opening a property shows its 70%
box, and lots on the Not-interested list drop out.

## Slim page and zoning on the card (Unified Deal Map, build step 3; 2026-11-01)

The published page had grown to 15.8 MB against the 16 MB page limit, and it has been edited in claude.ai chats since these
scripts assembled it, so the published version is the source. `kc_slim_map.py <published index.html> <out dir>` moves its data
next to the page as gzip text: the sites, the Shoreline basemap and the county table (`d/p`, `d/b`, `d/kc`.gz.txt) load first,
then the app script (now `<script type="text/plain" id="app">`) runs; the eight layers (`l/*.gz.txt`) load in `loadLayers()`.
Every piece is checked to round-trip, and only seven lines of app code change. The page is 264 KB.

`kc_map_zoning.py <index.html>` adds the parcel card's **Zoning & units allowed** section. It loads ArchDraw's zoning data
(`z/zoning-matrix.js`, `z/middle-housing.js`, `z/wa-statewide.js`, from the ArchDraw repo) with the first card and counts the
homes with `effectiveZoning()` from the Assessor zone, the lot area and the distance to Link (`s/fit` `lrt`; Seattle's transit
count applies within 1/4 mile, Shoreline's within 1/2 mile). RapidRide stops and critical areas are not measured on the card;
the screen card measures critical areas.

Check: on the 780 screened lots (one has no Assessor record) the card's count matched the deal system's for 778; one Seattle
LR3 lot is in a zone neither models, and one lot sits on the 1/4-mile line (Link 1,346 ft on the map, 1,290 ft on the screen).

## Comps, best use and offers on the card (build steps 5 and 6; 2026-11-01)

`hub.js_comps_data <dir>` packs what the card needs into `m/`: King County sales, the Assessor facts for the target ZIPs, the
studied lots' comps, HUD rents, the screened lots' screen cards and the day's rates with the ZIP sale ratios. The engines are
ArchDraw's `lib/comps.js`, `lib/underwrite.js` and `data/cost-settings.js` (published as `e/`), checked against this kit's Python
by `hub.js_comps_parity` and `hub.js_parity`.

`kc_map_comps.py` adds the **Comps** section (saved comps for studied lots, computed for any other lot in the target ZIPs, each
product's comps drawn on the map). `kc_map_bestuse.py` adds **Best use & offers**: every plan ranked by the most you can pay, the
best plan's offers A, B and C with seller nets and percent of market value, and a button that saves those numbers onto your deal
record (`u` on the entry in your private store). Screened lots are underwritten from their screen card, as the deal system does;
others from the Assessor facts, the zoning data and the site fit at the likely price. **Cost settings** opens a panel with both
cost models; your changes are kept in your private store (`cost-settings` in `data/users/<you>`) or, signed out, this browser.

Check: through the card's own code, all 578 lots with an offer get the deal system's plan, ceiling, offers A/B/C and seller net.

## The CRM on the map (build step 7; 2026-11-01)

`kc_map_crm.py <index.html>` gives every saved deal a **Pipeline** section under the deal bar: the stages (lead, screen, outreach,
offer, contract and due diligence, closing, owned; side stages watch, lost and not interested), a checklist at each step, the lead
source, the screen call (pursue, watch or reject), a touch log (date, channel, outcome, note), the offers sent and the next
follow-up date. Ticks the record answers itself are filled in (numbers saved, an offer logged, a talk logged). Logging a touch
sets the next follow-up a week out, an offer within 3 days; "asked not to be contacted" turns follow-ups off. It is all kept on
the deal's entry in your private store as `k` (see the comment above `STAGES` in the page); "not interested" is the rejection the
searches already use, and a deal set aside keeps its record so Undo brings it back. The **Today** card lists follow-ups due today
and overdue, active deals with no follow-up date, and the weekly scorecard (touches, days with outreach, offers sent against the
target of 2–3). My deals shows each deal's stage, and its CSV carries the stage, source, touches, follow-up and offers.

The mail batch is not built: it waits for an attorney's check on mail campaigns that use owner names (RCW 42.56.070).

The patch also lets the parcel card's sections shrink to the sidebar (the comps table widened the whole card in a narrow window)
and dates the saved numbers by the local day.

## The deal board inside the map (build step 8; 2026-11-01)

`kc_map_board.py <index.html>` (after `kc_map_crm.py`) adds the **Deal board**, a second page over the map opened from the button
under the header stats. It reads the same deal records as the parcel cards and the Today card, so there is no separate data entry:
tiles for active deals, deals due this week, offers sent and touches this week; the funnel by stage (side stages after a break,
"not interested" counting only saved deals set aside); offers and touches per week over the last 12 weeks, with the weeks as a
table; the deals due in the next 7 days and overdue; and every deal in one table, filtered by stage from the funnel or the chips.
A deal opens its parcel on the map. The chart hue is the dataviz reference blue, checked against the page's light and dark panels.

The deal system's own board (`hub/board_server.py`) stays as the deal system's view of its studied lots.

## Weekly refresh (build step 9; 2026-11-01)

| Step | Command | Output |
|---|---|---|
| 30. Refresh | `python kc/kc_refresh.py` (run by the Claude app's scheduled task "Map data refresh", Saturdays 7 am; its prompt is `kc/refresh_task.md`) | `data/kc/refresh/runs/<date>/`: `files/` at their published paths, `manifest.json`, `report.md`, `run.log` |
| 31. After the publish | `python kc/kc_refresh.py --mark-published <run dir>` | `data/kc/refresh/published.json`: what the map now holds |
| 32. Map | `python kc/kc_map_refresh.py <page>` (after the board patch) | data date in the header, sold since saved, new on the target list |

**What a run does.** It takes the week's rates from FRED and asks the county for the dates of its six Assessor files (one HEAD
request each). When the county has posted new ones, it downloads them one at a time and rebuilds, in this order:
1. the 1-to-1 comps (`kc_comps.py`);
2. the cards and search (`kc_county_details.py`);
3. the target list (`kc_target_gather.py`, `kc_target_score.py`, `kc_target_page.py`);
4. the comps store (`hub.sales_build`).

Each run then:
- screens up to 25 lots new to the qualifying tiers that have no screen card yet (`hub.batch_screen --new 25`);
- writes the map's comps tables (`m/`, `hub.js_comps_data`) and `r/` (see below).

Every 90 days the run also refreshes the parcel outlines, the OpenStreetMap buildings and the site fit. Each one is downloaded
into a fresh folder, and the old folder comes back if the download fails or comes up more than 2% short.

**`r/` on the map.**
- `r/refresh.json` holds the county's file date, the run date, the 30-year rate, and the lots new to the first three tiers or
  moved up a tier in the last 8 weeks. Those lots are tracked in `data/kc/refresh/targets_seen.json`.
- `r/sold.gz.txt` holds the latest recorded sale or transfer per parcel over the last 18 months: date, price and deed type, with
  no names.

The map shows the date in its header and on every card's source note. It flags a saved deal that has a sale recorded after its
lead came up, on the deal's card, the Today card and the deal board, unless the deal is under contract or later, already lost, or
was kept active after that sale. It marks new and moved-up lots on the target list, which also gets a filter for them.

**Checks before anything is staged.** If any check fails, the run stops, nothing is staged, and the map keeps last week's data.
- The two parity checks run against `data/kc/refresh/engine/`: `hub.js_parity`, and `hub.js_comps_parity --live 120`, which values
  120 studied lots again in Python on the new sales file (saved study results come from the sales file of their day, so they
  differ from the map after any refresh for that reason alone). The engine folder is a copy of
  the map's own `e/` files (`lib/underwrite.js`, `lib/comps.js`, `data/cost-settings.js`, `data/cost-index.js`). When ArchDraw's
  engine changes and `e/` is republished, copy the new files there too.
- Counts are compared with the last run: parcels within 1%, and no drop or jump past what a week of new sales explains.
- Every changed file is scanned for the individual buyer and seller names in the county's sales file from the last 3 years. A
  hit lists the files in the report; the names themselves go only to `name_hits.txt` in the run folder, which stays local.

**Publishing.** Only changed files are staged, in batches of at most 60 MB and 200 files. `r/refresh.json` goes in the last batch,
so the map's date changes only when everything else is up. The scheduled task does the rest:
1. reads the map artifact;
2. publishes each batch with the page unchanged;
3. runs `--mark-published`.

`latest.json` names the newest run and its status: `ready to publish`, `nothing to publish`, `failed` or `published`.

**Changes to the scripts it runs.**
- `kc_county_details.py` now clears only `c/` and `x/`. It used to delete `s/` and `t/` too.
- The date `kc_county_details.py` writes comes from the county's sales file.
- `kc_target_score.py` scores as of the run date instead of a fixed Oct 22.
- `hub/config.py` reads the ZIP sale ratios from `data/hub/zip_ratio.json`, which each rescore writes. That keeps screens, the
  deal system and the map's likely prices in step with the target list.
- `kc_comps.py` takes parcel centres from the parcel outlines already on disk and fetches only what is missing. A failed fetch
  used to drop those sales without a word: the October pool kept 29,449 sales, and the Oct 30 county data gives 55,500.
- `kc_county_details.py` leaves out a permit description that is only an individual buyer's or seller's name from the sales file.
  The county's descriptions are free text, and the first run's name scan found 334 of them on the cards.
- The name scan skips strings that are recorded plat names, since a plat name is the land's legal description.
- `hub/comps.py` `comps()` takes `save=False`, so the live parity check can value lots without writing over the saved studies.
- HUD rents stay a yearly hand update. The report reminds you from September 2027.

## The property card, redone (UI upgrade, phase 1; 2026-11-02)

`kc_map_card.py <index.html>` (after `kc_map_refresh.py`) rebuilds the parcel card. Measured on a target lot before the change: the card
was 4,382 px tall (about five laptop screens) and gave two answers to the same questions: a $696k maximum offer in the target-list box
beside $712k in Best use & offers, and two finished values and two comps sections.

- **Decision first.** A summary under the address shows the stage and next follow-up (or "sale recorded"), then the most you can pay
  from the full underwriting, the market value, the best plan and offers A, B and C. Until the underwriting finishes it shows the
  assessed value or the matched-sales estimate, and for lots outside the target ZIPs it says the underwriting does not cover them.
- **Four tabs.** Numbers (offers, comps, the target-list screen as a collapsed footnote), Property (facts, site fit, zoning, links),
  Pipeline (the CRM) and History (sales, tax, permits). The last tab used stays selected from one property to the next. The older
  comparable-sales table appears in Numbers only for lots the new comps do not cover.
- **Actions in reach.** A bar at the bottom stays on screen: Log touch and Log offer jump to those fields on the Pipeline tab, Save as
  deal for a new lead, Street View, Not interested (Undo once set aside). The offer form on a deal's pipeline now shows from the Lead
  stage on, because logging an offer already moves the deal to the offer stage.
- **Back and Forward work.** Opening a property adds a step to the browser history with `#p=<parcel>&y=&x=&t=<tab>`. Back closes it,
  Forward reopens it, and a link with that address opens the property. A property opened from a link closes in place.
- **Phones.** An open property fills the screen, and its buttons are at least 40 px tall.
- **Classic card.** "Use the classic card" at the bottom of the Property tab switches to the old layout (kept in this browser), and
  "Use the new card" switches back. Both are built from the same sections.

Tested through the card's own code: the summary's most-you-can-pay matched the Best use table, the touch and offer jumps, Back, Forward and
a reload on a link, the classic switch, the fallback state, light and dark mode, and a 375 px phone width. Not testable outside claude.ai:
whether the address changes reach the browser's own address bar and Back button inside the claude.ai page.

**Offers, redrawn (phase 1b; `kc_map_offers.py <index.html>`, after `kc_map_card.py`).** The Best use & offers section was two tables
(four and five columns) that wrapped word by word in the 380 px sidebar. Now offers A, B and C are three cards: the price and its percent of
market value, what the offer is (cash or hard money; the percent down with the seller carrying the land; an option that closes when the
plat records), what the seller nets at closing and in all, and what you net. The plans are a ranked list with the best one tagged, each
with its percent of market value, its net at the likely price and its finished value. The warning for a lot that is not screened yet
stays at the top, and the rates and cost-model line moved to a footnote. Every figure the tables held is still there: checked against
the underwriting for all 3 offers and all 3 plans on a target lot, and through the same builder for the new-build exception, no plan
meeting the rule, an unscreened lot, no market value, and hold and live-in plans (the last two with made-up numbers, because no lot
that can be opened here has them).

## Navigation: the Deal Map and the builder research page (UI upgrade, phase 2; 2026-11-02)

| Step | Command | Output |
|---|---|---|
| 33. Navigation | `python kc/kc_map_nav.py <index.html>` (after `kc_map_offers.py`) | the Deal Map page |
| 34. Builder page | `python kc/kc_map_builders.py <index.html> <builders.html>` | the builder research page, from the same source |

Publish both files next to each other; the Deal Map's **Builders** button opens `builders.html` and its **← Deal map** button opens `index.html`.
Both pages carry the same app. `<html data-page="builders">` is the only difference between them.

- **The Deal Map does not load the builder and project tables** (`d/kc`, `d/p`: about 2 MB). Measured once on this laptop, with the same wait
  before reading: the page downloads 5.5 MB against 7.5 MB, holds about 206 MB in the browser against 553 MB, and has 4,186 page elements
  against 8,395. The map shows only what the deal work uses: target-list diamonds, saved homes and your deals. The 911 markers are those
  (target list 498, saved homes 232, drive for dollars 170), not the project dots, which are drawn on a canvas.
- **Two sections instead of six stacked cards and a card picker.** *Deals* holds Today and My deals; its tab shows how many follow-ups are
  due. *Find leads* holds Find properties, the Target list, Saved homes (Zillow) and Drive for dollars, with one open at a time and its
  list under the cards. The section and the open source are remembered in this browser. Opening a card from elsewhere (for example
  "Show as search" on My deals) brings its section forward.
- **One search box**, always at the top. An address opens the property; anything else is read as plain words by Find properties.
- **Layers** are behind a button instead of covering the map; the legend lists only what the Deal Map shows.
- **Zillow saved homes are a lead source.** A property saved as a deal within about 40 m of a saved home gets Zillow as its lead source
  (Target list and Drive for dollars still come first). The saved homes keep their own card and map layer under Find leads.
- **Builder research page.** Title "Builder research", the builder stats, the project list, the Build-site filters card and the map's
  project dots; the deal cards, layers and Deal board button are not shown, and the deal layers are not drawn.
- Not tested outside claude.ai: that the two published pages link to each other inside the claude.ai viewer.

## Startup that cannot hang quietly (2026-11-03)

`kc_map_robust.py <index.html>` (after `kc_map_nav.py`, before `kc_map_builders.py`). The live map sat on "Loading county sites and lot layers…"
and the page gave no way to tell a slow file from a failed one or from its own script stopping. The published page and every startup file
were checked byte for byte against the working copies, which load fine, so the cause is in the live environment; this patch makes the
page say which.

- **Timeouts and retries.** Every file fetch gives up after 45 s and is tried up to three times (a 404 is not retried). No
  AbortController: `Promise.race`, as the project rules require. `?tmo=<ms>` in the address shortens the wait for testing.
- **The status pill names each step** ("Loading trees…", "Loading lot lines…") and, when a step fails, says what could not be loaded and
  offers a Reload button.
- **A broken script is reported.** If the page's script throws while the pill is showing, the pill says "Something stopped the map:"
  with the error and its line number, and stops overwriting that message.
- **Lot lines load when you zoom in.** Parcels, buildings and the county's lot lines (3.5 MB) are drawn only from zoom 15-16, so they are
  fetched once, the first time the map reaches zoom 14 or a property is opened. Startup falls from 5.5 MB to 2.0 MB.

Tested locally with a file that never answers (gives up after three tries), one that fails twice then answers (loads), a missing file
(one try), a deliberately thrown error in the page script and a missing base-map file (each reported in the pill), and the property card
and the builder page unchanged. Not testable here: the live claude.ai viewer.
