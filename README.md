# Trade Intel — find the builders, designers and trades who actually deliver

Builds a ranked contact list of GCs, builders, architects/designers and trade
subcontractors from public permit records, scored on what the city's own data
shows: how many ground-up projects they finished, how often the city sent their
plans back, how fast permits issued, and how often inspections failed.

Built first for **Shoreline, WA** (eTRAKiT portal). Works for any TRAKiT city by
changing `etrakit_base` in config.yaml.

## Run it (Claude Code)
```
pip install -r requirements.txt && playwright install chromium
```
Then ask Claude Code: *"Run the trade-intel pipeline for 2016–2026: permit-harvester,
trade-linker, license-enricher, reputation-enricher, scorer."* Each agent is in
`.claude/agents/`. Full SFR history takes a few hours at 1 request/second.

## Pipeline
| Step | Agent | Script | Output |
|---|---|---|---|
| 1 | permit-harvester | harvest_etrakit.py --prefix | data/permits.csv |
| 2 | trade-linker | harvest_etrakit.py --parcels | data/trade_permits.csv |
| 3 | license-enricher | enrich_li.py | data/firms_li.csv |
| 4 | reputation-enricher | enrich_reputation.py + web | data/firms_rep.csv |
| 5 | scorer | score.py | data/scorecard.xlsx |

## What the city data can and can't tell you
- **Applicant ≠ architect.** The applicant on a building permit is whoever submitted it:
  usually the architect or designer, sometimes the developer or a permit expediter.
- **Resubmittals** count review results of "RESUBMITTAL REQUIRED". Large or complex
  projects naturally draw more; compare firms within the same category.
- **ARCHIVED / DESTROYED** status means older records were closed out (retention);
  review history may be missing. Treat ARCHIVED as completed.
- Townhouse permits are issued **per building**, not per unit or per project.
  `projects` counts distinct parcels.
- Shoreline's search is capped at 100 rows; the harvester splits automatically.
- Public records only. No logins, no CAPTCHA bypass, polite rate limits.

## Pilot run (Oct 2026, Shoreline)
`data/shoreline_pilot_2026-10_export.txt` holds the first pull: 371 TWN/MFR permits,
221 ground-up buildings under 10 units, 98 projects, 125 project parcels' trade permits,
and L&I matches. The scorecard built from it is `Shoreline_Trade_Intel.xlsx`.
Next run: add `SFR` to `--prefix` to cover new single-family homes, ADUs and DADUs.

## Gotchas found in the pilot
- The grid keeps the previous page index after a new search. Always click First page.
- Fuzzy L&I name matches are often wrong (e.g. "WICK HOMES" matched "RENWICK HOMES").
  Only exact normalized matches should populate contact fields; flag the rest.
- Large parcels carry decades of unrelated permits. Only count trade permits applied
  from 12 months before the project's first building permit onward.
- Utility and franchise work (SPU, City Light, water district, telecom) shows up as
  right-of-way permits. Keep it separate from hireable subcontractors.
