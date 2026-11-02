# Scheduled task: Map data refresh (Saturdays 7 am)

Create it in the Claude desktop app's scheduled tasks: name "Map data refresh (Saturdays)", schedule `0 7 * * 6` (every Saturday at
7:00 am, local time), and this prompt. It runs while the app is open; if the app is closed at 7 am, it runs the next time the app opens.

---

Weekly refresh of the King County Build Map's data (Unified Deal Map, build step 9). You work only in the trade-intel kit at C:/Users/INTEL_8GB_MADO/AGENT/trade-intel-agent-kit/trade-intel (the "kit") and only on the map artifact https://claude.ai/artifact/6HKfjNj5VZzqGpe1fkfrs6 (the "map"). The kit's kc/README.md section "Weekly refresh (build step 9)" explains the pieces.

1. Run the refresh with the Bash tool in the background (run_in_background) and wait for its completion notice; do not poll or sleep. It takes about 15 minutes, longer when the county posted new files or the quarterly refresh is due:
   cd "C:/Users/INTEL_8GB_MADO/AGENT/trade-intel-agent-kit/trade-intel" && PYTHONIOENCODING=utf-8 .venv/Scripts/python.exe kc/kc_refresh.py
2. Read data/kc/refresh/latest.json in the kit, then the report.md it names.
   - status "failed": publish nothing. Reply with the report's status line (the reason it stopped) and say the map keeps last week's data. Stop.
   - status "nothing to publish": reply in one or two lines (county files new or not, the 30-year rate line). Stop.
   - status "ready to publish": continue.
3. Read the map with the Artifact tool (action "read", url = the map). The result names a local file holding the full page. Do not change that page; you publish it as it is.
4. Read the manifest.json that latest.json names. Copy its "root" folder (the staged files at their published paths, e.g. c/..., x/..., m/..., r/...) into your scratchpad directory, keeping the folder structure, because publish sources must sit under your working directory or scratchpad. Then publish each entry of "batches", in order, with the Artifact tool:
   - action "publish", url = the map, file_path = the page file from step 3, root = your scratchpad copy of the root folder;
   - files = a map whose keys are the batch's "files" keys (the published paths) and whose values are the same paths (relative to root); in the last batch, also map each path listed in "remove" to null;
   - label "Data refresh <date> <n> of <total>"; do not pass capabilities, icon, contract or force.
   If a publish is refused because the map changed, read the map again (step 3) and retry that batch once with the newly saved page file. Stop at the first batch that still fails.
5. Only when every batch is published, run:
   cd "C:/Users/INTEL_8GB_MADO/AGENT/trade-intel-agent-kit/trade-intel" && .venv/Scripts/python.exe kc/kc_refresh.py --mark-published "<the run folder named in latest.json>"
   If any batch failed, do not run it; say which batches went out and which did not (the next run stages the remaining files again).
6. Reply with a short summary in plain words: whether the county posted new files and the date of its records; the 30-year mortgage rate; how many lots are new to the target list or moved up; the lots screened this week with their calls (at most 10 rows from the report's table: address, call, why); how many files and MB went to the map; and any warnings in the report (for example the HUD rent reminder).

Rules: change no code, data or page content yourself, and do not run other scripts. Never print API keys or the contents of .env. Never write owner, buyer, seller or taxpayer names anywhere, and do not open name_hits.txt if a run left one; report only that the name scan stopped the run. Never publish when the status is not "ready to publish". Never delete the artifact or any file in it except paths listed in "remove". Public records only: no logins and no CAPTCHA.
