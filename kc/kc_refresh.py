"""Weekly refresh of the map's data (Unified Deal Map, build step 9). Run with cwd = kit dir:
  python kc/kc_refresh.py                  rates; the county's files if it posted new ones; rebuild, check, stage what changed
  python kc/kc_refresh.py --force          rebuild the county data even when the county's files have not changed
  python kc/kc_refresh.py --quarterly      also refresh parcel outlines, OpenStreetMap buildings and site fit (runs by itself every 90 days)
  python kc/kc_refresh.py --mark-published <run dir>    after every batch of that run is on the map: record what the map now holds
Writes data/kc/refresh/runs/<date>/ (files/ at their published paths, manifest.json with the publish batches, report.md, run.log)
and data/kc/refresh/latest.json. Nothing is published here: the weekly Claude task publishes the batches, then marks them.

Order: rates (FRED) -> county check (one HEAD request per file) -> download and unzip what changed -> [quarterly: parcels, OSM, site
fit] -> 1-to-1 comps, cards and search, target list, comps store -> screen up to 25 lots new to the qualifying tiers -> the map's
comps tables (m/) -> sales since the last 18 months (r/sold) and the run's facts (r/refresh.json) -> checks -> stage.
Checks before anything is staged: the two JavaScript-vs-Python parity checks against the map's own engine files (engine/ here),
counts against the last run (a drop or a jump means a broken build), and a scan of every changed file for the individual buyer and
seller names in the county's sales file (RCW 42.56.070(9)): any hit stops the run. Public records only, one download at a time."""
import argparse, base64, datetime as dt, email.utils, glob, gzip, hashlib, json, os, re, shutil, subprocess, sys, time, zipfile
import pandas as pd
import requests

R, ASR, OUT = "data/kc/refresh/", "data/kc_assessor/", "data/kc/county_out/"
CSV = ASR + "csv/"
BASE = "https://aqua.kingcounty.gov/extranet/assessor/"
ZIPS = {"Lookup.zip": "Lookup.zip", "Parcel.zip": "Parcel.zip", "Permit.zip": "Permit.zip", "Real%20Property%20Account.zip": "Real_Property_Account.zip",
        "Real%20Property%20Sales.zip": "Real_Property_Sales.zip", "Residential%20Building.zip": "Residential_Building.zip"}
UA = {"User-Agent": "trade-intel research (public records)"}
MAP = "https://claude.ai/artifact/6HKfjNj5VZzqGpe1fkfrs6"
ENGINE = R + "engine"             # lib/underwrite.js, lib/comps.js, data/cost-settings.js, data/cost-index.js: the map's e/ files
TIERS = ["Qualifies at market", "Qualifies at ≤15% off", "Stretch (15–25% off)", "Fails"]
M_FILES = ["sales.gz.txt", "subjects.gz.txt", "results.gz.txt", "screens.gz.txt", "hud.json", "rates.json"]
QUARTER, NEW_DAYS, SCREEN_CAP, SOLD_MONTHS, BATCH_MB, BATCH_FILES = 90, 56, 25, 18, 60, 200
ENT = re.compile(r"\b(LLC|L L C|INC|CORP|CO|COMPANY|LP|LLP|LTD|TRUST|HOMES?|BUILDERS?|CONSTRUCTION|DEVELOPMENT|INVESTMENTS?|PROPERTIES|"
                 r"PARTNERS|HOLDINGS|BANK|MORTGAGE|ASSOCIATION|CITY OF|COUNTY|STATE OF|HOUSING|CHURCH|SCHOOL|GROUP|VENTURES|CAPITAL)\b")
TODAY = dt.date.today()
ENV = dict(os.environ, PYTHONIOENCODING="utf-8", KC_TODAY=TODAY.isoformat())


class Stop(Exception): pass


def jload(p, d=None):
    try: return json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError): return d


def jsave(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True); tmp = p + ".tmp"
    json.dump(o, open(tmp, "w", encoding="utf-8"), indent=1, ensure_ascii=False); os.replace(tmp, p)


def gzread(p):
    raw = open(p, "rb").read()
    if raw[:3] == b"H4s": raw = base64.b64decode(raw)
    return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)


def gzwrite(p, o):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w").write(base64.b64encode(gzip.compress(json.dumps(o, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), 9, mtime=0)).decode("ascii"))


def sha(p):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


class Run:
    def __init__(self, d):
        self.d, self.steps, self.notes, self.warn = d, [], [], []
        os.makedirs(d, exist_ok=True); self.log = open(d + "run.log", "a", encoding="utf-8")

    def say(self, m):
        line = f"{time.strftime('%H:%M:%S')} {m}"; print(line, flush=True); self.log.write(line + "\n"); self.log.flush()

    def sh(self, name, cmd, timeout=3 * 3600):
        self.say(f"--- {name}: {' '.join(cmd)}"); t0 = time.time()
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ENV, text=True, encoding="utf-8", errors="replace")
        tail = []
        for line in p.stdout:
            self.log.write(line); tail = (tail + [line.rstrip()])[-12:]
        self.log.flush(); rc = p.wait(timeout=timeout); secs = round(time.time() - t0)
        self.steps.append(dict(step=name, ok=rc == 0, secs=secs, last=tail[-1] if tail else ""))
        self.say(f"    {name}: exit {rc} in {secs}s")
        if rc: raise Stop(f"{name} failed (exit {rc}): " + " | ".join(tail[-4:]))
        return tail


# ---------- the county's files ----------
def county_check(run):
    out = {}
    for u, name in ZIPS.items():
        h = requests.head(BASE + u, headers=UA, timeout=60, allow_redirects=True); h.raise_for_status()
        lm = email.utils.parsedate_to_datetime(h.headers["Last-Modified"]).astimezone()
        out[name] = dict(url=BASE + u, lm=lm.isoformat(), size=int(h.headers.get("Content-Length") or 0)); time.sleep(1)
    run.say("county files: " + ", ".join(f"{n} {v['lm'][:10]}" for n, v in out.items()))
    return out


def download(run, name, info):
    dest = ASR + "raw/" + name; tmp = dest + ".part"; t0 = time.time()
    with requests.get(info["url"], headers=UA, stream=True, timeout=180) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for b in r.iter_content(1 << 20): f.write(b)
    if info["size"] and os.path.getsize(tmp) != info["size"]: raise Stop(f"{name}: got {os.path.getsize(tmp):,} bytes, expected {info['size']:,}")
    with zipfile.ZipFile(tmp) as z:
        bad = z.testzip()
        if bad: raise Stop(f"{name}: damaged member {bad}")
    os.replace(tmp, dest); run.say(f"    downloaded {name} ({os.path.getsize(dest) / 1e6:.0f} MB, {time.time() - t0:.0f}s)")
    inner = {}
    with zipfile.ZipFile(dest) as z:       # only the CSV members, by base name: nothing outside csv/ is written
        for m in z.infolist():
            base = os.path.basename(m.filename)
            if not base.lower().endswith(".csv") or base != m.filename: continue
            with z.open(m) as src, open(CSV + base + ".part", "wb") as o: shutil.copyfileobj(src, o, 1 << 20)
            os.replace(CSV + base + ".part", CSV + base)
            inner[base] = [m.file_size, "%d-%02d-%02d" % m.date_time[:3]]
    return inner


def inner_of_local():
    inner = {}
    for name in ZIPS.values():
        try:
            with zipfile.ZipFile(ASR + "raw/" + name) as z:
                for m in z.infolist():
                    if m.filename.lower().endswith(".csv"): inner[os.path.basename(m.filename)] = [m.file_size, "%d-%02d-%02d" % m.date_time[:3]]
        except (OSError, zipfile.BadZipFile): pass
    return inner


# ---------- quarterly: parcel outlines, OpenStreetMap, site fit ----------
def fresh(run, name, d, cmd, keep=0.98):
    """Rebuild a resumable download folder from scratch; the old one comes back if the run fails or comes up short."""
    d = d.rstrip("/"); prev = d + ".prev"; shutil.rmtree(prev, ignore_errors=True)
    n0 = len(os.listdir(d)) if os.path.isdir(d) else 0
    if os.path.isdir(d): os.rename(d, prev)
    try:
        run.sh(name, cmd)
        n1 = len(os.listdir(d))
        if n0 and n1 < keep * n0: raise Stop(f"{name}: {n1} files against {n0} last time")
    except BaseException:
        shutil.rmtree(d, ignore_errors=True)
        if os.path.isdir(prev): os.rename(prev, d)
        raise
    shutil.rmtree(prev, ignore_errors=True)


# ---------- counts, targets, sold, names ----------
def counts():
    c = {}
    m = jload(OUT + "x/meta.json", {}); c["parcels"] = m.get("rows")
    c["cells"] = len(glob.glob(OUT + "c/*_*.gz.txt"))
    comps = jload(OUT + "c/comps.json"); c["comps"] = len(comps) if comps else None
    t = jload("data/kc/target/targets.json", {}); c["targets"] = len(t.get("rows", [])) or None
    c["qualify"] = sum(r["tier"] in TIERS[:2] for r in t.get("rows", [])) if t else None
    c["sales"] = (jload(OUT + "m/sales.json") or {}).get("n")
    if os.path.exists(OUT + "r/sold.gz.txt"): c["sold"] = len(gzread(OUT + "r/sold.gz.txt")["d"])
    return c


LIMITS = {"parcels": (.01, .01), "cells": (.02, .05), "comps": (.03, .15), "targets": (.10, .15), "qualify": (.5, 1.0), "sales": (.02, .15), "sold": (.15, .30)}


def check_counts(before, after):
    bad = []
    for k, (down, up) in LIMITS.items():
        a, b = before.get(k), after.get(k)
        if not a or b is None: continue
        if b < a * (1 - down) or b > a * (1 + up): bad.append(f"{k} {a:,} -> {b:,}")
    return bad


def target_changes(old_rows, seen):
    """New on the list (not in the first three tiers before) and moved up a tier, kept with the date first seen."""
    rows = jload("data/kc/target/targets.json", {}).get("rows", [])
    if seen is None: seen = {r["pin"]: dict(f=None, t=TIERS.index(r["tier"])) for r in old_rows}
    day = TODAY.isoformat(); new = up = 0
    for r in rows:
        t = TIERS.index(r["tier"]); s = seen.get(r["pin"])
        if t < 3 and (s is None or s["t"] == 3): seen[r["pin"]] = dict(f=day, t=t); new += 1
        elif s is None: seen[r["pin"]] = dict(f=None, t=t)
        else:
            if t < s["t"] and s["t"] < 3: s["u"] = [s["t"], day]; up += 1
            s["t"] = t
    gone = set(seen) - {r["pin"] for r in rows}
    for p in gone: seen[p]["t"] = 3
    return seen, new, up


def recent(seen):
    cut = (TODAY - dt.timedelta(days=NEW_DAYS)).isoformat()
    tnew = {p: s["f"] for p, s in seen.items() if s.get("f") and s["f"] >= cut and s["t"] < 3}
    tup = {p: s["u"] for p, s in seen.items() if s.get("u") and s["u"][1] >= cut and s["t"] < 3}
    return tnew, tup


def sold_file(asof):
    """Every recorded sale or transfer in the last 18 months, the latest per parcel: the map flags saved deals sold after they
    came up. Date, price and deed type only; no names are read."""
    since = pd.Timestamp(TODAY) - pd.DateOffset(months=SOLD_MONTHS)
    lk = pd.read_csv(CSV + "EXTR_LookUp.csv", dtype=str, encoding="latin-1"); lk.columns = ["t", "i", "d"]; lk = lk.apply(lambda c: c.str.strip())
    deed = {i: d for t, i, d in zip(lk.t, lk.i, lk.d) if t == "6"}
    parts = []
    for ch in pd.read_csv(CSV + "EXTR_RPSale.csv", dtype=str, encoding="latin-1", chunksize=400_000,
                          usecols=["Major", "Minor", "DocumentDate", "SalePrice", "SaleInstrument"]):
        d = pd.to_datetime(ch.DocumentDate, format="%m/%d/%Y", errors="coerce"); ch = ch[d >= since].assign(date=d[d >= since])
        ch = ch.assign(pin=ch.Major.str.strip().str.zfill(6) + ch.Minor.str.strip().str.zfill(4),
                       price=pd.to_numeric(ch.SalePrice, errors="coerce").fillna(0).astype(int), ins=ch.SaleInstrument.fillna("").str.strip())
        parts.append(ch[ch.pin.str.fullmatch(r"\d{10}")][["pin", "date", "price", "ins"]])
    s = pd.concat(parts).sort_values(["pin", "date", "price"]).drop_duplicates("pin", keep="last")
    words = sorted({deed.get(i, "") for i in s.ins}); wi = {w: n for n, w in enumerate(words)}
    gzwrite(OUT + "r/sold.gz.txt", dict(asof=asof, since=since.strftime("%Y-%m-%d"), p="".join(s.pin), d=[int(x) for x in (s.date - pd.Timestamp("1970-01-01")).dt.days],
                                        v=[int(x) for x in s.price], k=[wi[deed.get(i, "")] for i in s.ins], w=words))
    return len(s)


def norm(x): return re.sub(r"\s+", " ", x).strip().upper()


def individual_names():
    since = pd.Timestamp(TODAY) - pd.DateOffset(years=3); out = set()
    for ch in pd.read_csv(CSV + "EXTR_RPSale.csv", dtype=str, encoding="latin-1", chunksize=400_000, usecols=["DocumentDate", "SellerName", "BuyerName"]):
        ch = ch[pd.to_datetime(ch.DocumentDate, format="%m/%d/%Y", errors="coerce") >= since]
        for col in ("SellerName", "BuyerName"):
            for n in ch[col].dropna():
                n = norm(n)
                if len(n) >= 8 and " " in n and not ENT.search(n) and not re.search(r"\d", n): out.add(n)
    # a recorded plat's name is the land's legal description, not a person (a condo or plat association can sell under it)
    for ch in pd.read_csv(CSV + "EXTR_Parcel.csv", dtype=str, encoding="latin-1", chunksize=400_000, usecols=["PlatName"]):
        out.difference_update(norm(n) for n in ch.PlatName.dropna().unique())
    return out


STR = re.compile(r'"((?:[^"\\]|\\.)*)"')


def name_scan(files, names):
    hits = {}
    for path, src in files.items():
        txt = json.dumps(gzread(src), ensure_ascii=False) if src.endswith(".gz.txt") else open(src, encoding="utf-8", errors="replace").read()
        found = {norm(m.group(1)) for m in STR.finditer(txt)} & names
        if found: hits[path] = sorted(found)
    return hits


# ---------- what the map holds, and what changed ----------
def publish_set():
    s = {}
    for d in ("c", "x", "s", "t", "r"):
        for f in sorted(glob.glob(OUT + d + "/*")):
            if os.path.isfile(f) and not f.endswith((".tmp", ".part")): s[f"{d}/{os.path.basename(f)}"] = f
    for f in M_FILES:
        if os.path.exists(OUT + "m/" + f): s["m/" + f] = OUT + "m/" + f
    return s


def stage(run_dir, cur):
    pub = jload(R + "published.json", {})
    hashes = {p: sha(src) for p, src in cur.items()}
    changed = [p for p in cur if pub.get(p) != hashes[p]]
    removed = sorted(p for p in pub if p not in cur)
    files = run_dir + "files/"; shutil.rmtree(files, ignore_errors=True)
    for p in changed:
        os.makedirs(os.path.dirname(files + p), exist_ok=True); shutil.copy2(cur[p], files + p)
    order = {"c": 0, "x": 1, "s": 2, "t": 3, "m": 4, "r": 5}       # r/refresh.json goes last, with the final batch
    changed.sort(key=lambda p: (order[p[0]], p == "r/refresh.json", p))
    batches, b = [], dict(files={}, mb=0.0)
    for p in changed:
        mb = os.path.getsize(files + p) / 1e6
        if b["files"] and (b["mb"] + mb > BATCH_MB or len(b["files"]) >= BATCH_FILES): batches.append(b); b = dict(files={}, mb=0.0)
        b["files"][p] = os.path.abspath(files + p).replace("\\", "/"); b["mb"] = round(b["mb"] + mb, 1)
    if b["files"] or removed: batches.append(b)
    if batches: batches[-1]["remove"] = removed
    return dict(map=MAP, run=os.path.abspath(run_dir).replace("\\", "/"), root=os.path.abspath(files).replace("\\", "/"), batches=batches,
                changed=len(changed), removed=removed, mb=round(sum(x["mb"] for x in batches), 1), hashes=hashes)


def mark(run_dir):
    m = jload(os.path.join(run_dir, "manifest.json"))
    if not m: sys.exit(f"no manifest in {run_dir}")
    jsave(R + "published.json", m["hashes"])
    lt = jload(R + "latest.json", {}); lt.update(status="published", published=dt.datetime.now().isoformat(timespec="minutes")); jsave(R + "latest.json", lt)
    shutil.rmtree(m["root"], ignore_errors=True)      # the staged copies; the sources stay in data/kc/county_out/
    print(f"recorded {len(m['hashes'])} files as on the map")


# ---------- the run ----------
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--force", action="store_true"); ap.add_argument("--quarterly", action="store_true")
    ap.add_argument("--mark-published"); ap.add_argument("--no-screen", action="store_true"); a = ap.parse_args()
    if a.mark_published: return mark(a.mark_published)
    day = TODAY.isoformat(); d = f"{R}runs/{day}/"; n = 2
    while os.path.exists(d + "manifest.json"): d = f"{R}runs/{day}-{n}/"; n += 1
    run = Run(d); st = jload(R + "state.json", {}); PY = sys.executable
    if "inner" not in st:      # first run: the outputs on the map were built from the zips already here
        st.update(inner=inner_of_local(), quarterly="2026-10-20"); st["built"] = dict(st["inner"])   # a copy: downloads update inner
    rep = dict(date=day, run=d, status="failed", county=None, rebuilt=False, quarterly=False)
    before = counts(); after = before; tchg = (0, 0); screened = []
    try:
        keep = jload("data/hub/rates.json")
        run.sh("rates", [PY, "-c", "from hub.rates import rates; r = rates(max_age_h=6); print({k: (v.get('date'), v.get('pct')) for k, v in r.items()})"])
        rt = jload("data/hub/rates.json", {})
        if any("pct" not in (rt.get(k) or {}) for k in ("MORTGAGE30US", "DPRIME")):    # FRED down: keep last week's rates, say so
            if not keep or any("pct" not in (keep.get(k) or {}) for k in ("MORTGAGE30US", "DPRIME")): raise Stop("FRED rates did not load and no earlier rates are kept")
            jsave("data/hub/rates.json", keep); rt = keep; run.warn.append("FRED did not answer; the map keeps last week's rates.")
        r30 = rt["MORTGAGE30US"]
        info = county_check(run); got = st.get("county", {})
        changed = [n for n, v in info.items() if (got.get(n) or {}).get("lm") != v["lm"] or (got.get(n) or {}).get("size") != v["size"]]
        for name in changed:
            st["inner"].update(download(run, name, info[name])); st.setdefault("county", {})[name] = info[name]; jsave(R + "state.json", st)
        rep["county"] = dict(files=info, downloaded=changed)
        quarterly = a.quarterly or (TODAY - dt.date.fromisoformat(st.get("quarterly", "2000-01-01"))).days >= QUARTER
        rebuild = a.force or quarterly or st["inner"] != st.get("built")
        asof = st["inner"].get("EXTR_RPSale.csv", [0, None])[1]      # the date the county wrote its sales file
        if asof: x = dt.date.fromisoformat(asof); ENV["KC_ASOF"] = f"{x:%B} {x.day}, {x.year}"
        if quarterly:
            fresh(run, "parcel outlines", "data/kc/county_parcels/", [PY, "kc/kc_county_parcels.py"])
            fresh(run, "OpenStreetMap", "data/kc/osm/", [PY, "kc/kc_osm_fetch.py"])
            run.sh("site fit", [PY, "kc/kc_site_fit.py"]); st["quarterly"] = day; rep["quarterly"] = True
        if rebuild:
            old_rows = jload("data/kc/target/targets.json", {}).get("rows", [])
            run.sh("1-to-1 comps", [PY, "kc/kc_comps.py"])
            run.sh("cards and search", [PY, "kc/kc_county_details.py"])
            run.sh("target list: gather", [PY, "kc/kc_target_gather.py"])
            run.sh("target list: score", [PY, "kc/kc_target_score.py"])
            run.sh("target list: pages", [PY, "kc/kc_target_page.py"])
            t = jload("data/kc/target/targets.json", {})
            jsave("data/hub/zip_ratio.json", dict(ratio=t.get("ratio"), ratio_all=t.get("ratio_all"), asof=asof, made=day))
            run.sh("comps store", [PY, "-m", "hub.sales_build"])
            seen, nw, up = target_changes(old_rows, jload(R + "targets_seen.json"))
            jsave(R + "targets_seen.json", seen); tchg = (nw, up)
            rep["sold"] = sold_file(asof); run.say(f"    sold file: {rep['sold']:,} parcels with a recorded sale since {SOLD_MONTHS} months ago")
            rep["rebuilt"] = True
        if not a.no_screen:
            md = f"data/hub/screens/batch-{day}-new.md"
            if os.path.exists(md): os.remove(md)
            run.sh("screen new targets", [PY, "-m", "hub.batch_screen", "--new", str(SCREEN_CAP)])
            if os.path.exists(md): screened = [l for l in open(md, encoding="utf-8").read().splitlines() if l.startswith("| ") and not l.startswith(("| Call", "| ---"))]
        run.sh("map comps tables", [PY, "-m", "hub.js_comps_data", OUT + "m"])
        tnew, tup = recent(jload(R + "targets_seen.json", {}))
        jsave(OUT + "r/refresh.json", dict(built=day, county=asof, posted=max(v["lm"] for v in info.values())[:10],
                                           rates=dict(r30=r30.get("pct"), date=r30.get("date")), tnew=tnew, tup=tup))
        # ---- checks ----
        run.sh("parity: underwriting", [PY, "-m", "hub.js_parity", "--archdraw", ENGINE])
        # saved study results come from the sales file of their day; --live values a spread of them again on today's file
        run.sh("parity: comps", [PY, "-m", "hub.js_comps_parity", "--archdraw", ENGINE, "--live", "120"])
        after = counts(); bad = check_counts(st.get("counts") or before, after)
        if bad: raise Stop("counts moved more than a rebuild should: " + "; ".join(bad))
        cur = publish_set(); pub = jload(R + "published.json", {})
        todo = {p: src for p, src in cur.items() if pub.get(p) != sha(src)}
        run.say(f"--- name scan: {len(todo)} changed files"); t0 = time.time()
        hits = name_scan(todo, individual_names()) if todo else {}
        run.steps.append(dict(step="name scan", ok=not hits, secs=round(time.time() - t0), last=f"{len(todo)} files"))
        if hits:
            open(d + "name_hits.txt", "w", encoding="utf-8").write("\n".join(f"{p}: {', '.join(v)}" for p, v in hits.items()))
            raise Stop("individual names found in " + ", ".join(f"{p} ({len(v)})" for p, v in hits.items()) + "; see name_hits.txt in the run folder (local only)")
        man = stage(d, cur); jsave(d + "manifest.json", man)
        if rebuild: st["built"] = dict(st["inner"])
        st["counts"] = after; st["last_run"] = day; jsave(R + "state.json", st)
        rep.update(status="ready to publish" if man["batches"] else "nothing to publish", files=man["changed"], mb=man["mb"], batches=len(man["batches"]))
    except Stop as e:
        rep["error"] = str(e); run.say("STOPPED: " + str(e))
    except Exception as e:      # anything unexpected stops the run the same way: nothing is staged
        rep["error"] = f"{type(e).__name__}: {e}"; run.say("FAILED: " + rep["error"])
    rep.update(steps=run.steps, counts_before=before, counts_after=after, targets_new=tchg[0], targets_up=tchg[1], warn=run.warn)
    open(d + "report.md", "w", encoding="utf-8").write(report(rep, screened))
    jsave(R + "latest.json", dict(run=os.path.abspath(d).replace("\\", "/"), date=day, status=rep["status"], error=rep.get("error"),
                                  manifest=os.path.abspath(d + "manifest.json").replace("\\", "/") if rep["status"] == "ready to publish" else None,
                                  report=os.path.abspath(d + "report.md").replace("\\", "/")))
    print(open(d + "report.md", encoding="utf-8").read())
    sys.exit(0 if rep["status"] != "failed" else 1)


def report(rep, screened):
    L = [f"# Map data refresh · {rep['date']}", "", f"**Status: {rep['status']}.**" + (f" {rep['error']}" if rep.get("error") else ""), ""]
    c = rep.get("county")
    if c: L += [("County files: new ones downloaded (" + ", ".join(c["downloaded"]) + ")." if c["downloaded"] else "County files: no new ones since the last run.")
                + (" Rebuilt the cards, search, target list and comps." if rep["rebuilt"] else ""), ""]
    if rep["quarterly"]: L += ["Quarterly: parcel outlines, OpenStreetMap buildings and site fit refreshed.", ""]
    rt = jload("data/hub/rates.json", {}).get("MORTGAGE30US", {})
    if rt.get("pct"): L += [f"30-year mortgage rate: {rt['pct']}% (Freddie Mac, {rt['date']}).", ""]
    if rep["rebuilt"]: L += [f"Target list: {rep['targets_new']} lots new to the first three tiers, {rep['targets_up']} moved up a tier.", ""]
    if screened: L += [f"Screened {len(screened)} lots new to the qualifying tiers:", "", "| Call | Address | ZIP | List tier | Likely price | 70% max offer | Plan | Why | Flags |",
                       "| --- | --- | --- | --- | --- | --- | --- | --- | --- |", *screened, ""]
    b, a = rep["counts_before"], rep["counts_after"]
    L += ["| Count | Before | After |", "| --- | ---: | ---: |"] + [f"| {k} | {b.get(k) if b.get(k) is not None else ''} | {a.get(k) if a.get(k) is not None else ''} |" for k in LIMITS] + [""]
    L += ["| Step | Result | Seconds |", "| --- | --- | ---: |"] + [f"| {s['step']} | {'ok' if s['ok'] else 'FAILED'} | {s['secs']} |" for s in rep["steps"]] + [""]
    if rep["status"] == "ready to publish": L += [f"To publish: {rep['files']} files, {rep['mb']} MB, in {rep['batches']} batches (manifest.json).", ""]
    L += [w for w in rep["warn"]] + ([""] if rep["warn"] else [])
    if TODAY >= dt.date(2027, 9, 1): L += ["HUD rents are FY2027 (hub/config.py HUD_SAFMR). HUD posts the next year's in September: update them.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    main()
