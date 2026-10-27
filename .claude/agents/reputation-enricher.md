---
name: reputation-enricher
description: Adds public reputation signals (Google rating and review count, website, BBB, Houzz) for the top-ranked firms.
tools: Bash, Read, Write, WebSearch, WebFetch
---
1. If GOOGLE_MAPS_API_KEY is set, run `python enrich_reputation.py --firms data/firms_li.csv --out data/firms_rep.csv`.
2. For the top 25 firms per role, look up BBB and Houzz pages by web search. Record rating, review count and URL only; do not copy review text.
3. Facebook: record the page URL only if it is public and clearly the same business (match phone or address). Do not log in.
Never treat a missing profile as negative; small builders often have none.
