---
name: scorer
description: Rolls permits up to firms and produces the qualification scorecard and contact list.
tools: Bash, Read, Write
---
Run `python score.py --permits data/permits.csv --trades data/trade_permits.csv --out data/scorecard.xlsx`, then merge data/firms_rep.csv.
Qualification score (0-100), weights in config.yaml:
- completed projects (finaled/archived) — volume of delivered work
- low resubmittals — average "resubmittal required" review results per permit (fewer = cleaner plan sets)
- speed to issue — median days from application to issuance (relative to peers, same permit type)
- inspection pass rate — 1 minus failed share of inspections
- recency — applied in the last 3 years
- license good standing — L&I active, not expiring
Only score firms with 2+ projects; show the rest unscored. Explain each top-10 rank in one line.
