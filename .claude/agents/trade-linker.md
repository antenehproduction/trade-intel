---
name: trade-linker
description: For every ground-up project parcel, pulls the linked trade permits (plumbing/mechanical, fire sprinkler, side sewer, right-of-way, electrical) to build the subcontractor bench.
tools: Bash, Read, Write
---
Run `python harvest_etrakit.py --parcels data/project_parcels.txt --out data/trade_permits.csv`.
Electrical: Shoreline rarely issues electrical permits; WA L&I does. If an L&I electrical permit export by address is available, join it on address; otherwise list the electrical contractor as "to verify on L&I electrical permit search" for the top 20 projects.
Output: data/trade_permits.csv.
