"""Trade-Intel FastAPI wrapper — SOP 1–3 pipeline in one HTTP call.

Endpoints
---------
POST /analyze   {address, price?}        → screen + comps + underwrite
GET  /health                             → {"ok": true}

Run from the trade-intel kit directory:
    uvicorn api.main:app --host 0.0.0.0 --port 8080
"""

import json, os, subprocess, sys, time
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

# -- kit root (parent of this file's directory) --------------------------------
KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HUB = os.path.join(KIT, "data", "hub")
FRESH_DAYS = 3

app = FastAPI(title="Trade-Intel API", version="1.0.0")


# -- models --------------------------------------------------------------------

class AnalyzeRequest(BaseModel):
    address: str
    price: Optional[float] = None
    units: Optional[int] = None        # your townhome count for the build plans (default: the estimate)
    sf: Optional[float] = None         # your square feet: per unit, or the total when sf_mode == "total"
    sf_mode: str = "unit"


class CompsProduct(BaseModel):
    low: Optional[int]
    base: Optional[int]
    high: Optional[int]
    per_sf: Optional[int]
    count: int
    thin: bool = False


class StrategyResult(BaseModel):
    name: str
    net: Optional[float]
    roc: Optional[float]
    gross: Optional[float]
    cost: Optional[float]
    cash_in: Optional[float]
    months: Optional[int]
    units: Optional[int]
    unit_sf: Optional[int]
    max_offer_base: Optional[float]
    max_offer_owner: Optional[float]


class AnalyzeResponse(BaseModel):
    pin: str
    address: str
    city: str
    zip: str
    zone: str
    likely_price: Optional[float]
    hard_stops: list
    flags: list
    comps: dict
    underwriting: Optional[StrategyResult]
    grade: str
    grade_why: str


# -- helpers -------------------------------------------------------------------

def _fresh(path: str) -> bool:
    if not os.path.exists(path):
        return False
    return time.time() - os.path.getmtime(path) < FRESH_DAYS * 86400


def _load(path: str):
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def _run(mod: str, pin: str, extra_args: list = None) -> tuple[int, str]:
    cmd = [sys.executable, "-m", f"hub.{mod}", pin] + (extra_args or [])
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", PYTHONIOENCODING="utf-8")
    p = subprocess.run(cmd, cwd=KIT, env=env, capture_output=True, text=True)
    last_err = (p.stderr.strip().splitlines() or [""])[-1]
    return p.returncode, last_err


def _same_build(have, want) -> bool:
    """a cached underwrite is reused only when it was run with the same build numbers (None = the estimate)"""
    norm = lambda b: None if not b else (b.get("units") or None, float(b["sf"]) if b.get("sf") else None, bool(b.get("total")))
    return norm(have) == norm(want)


def _grade(best_strategy: dict, screen_data: dict) -> tuple[str, str]:
    if best_strategy is None:
        return "D", "No viable build-to-sell strategy found"

    b = best_strategy.get("cases", {}).get("base", {})
    net = b.get("net") or 0
    roc_raw = b.get("roc") or 0
    # underwrite stores roc as a string like "23.4%" or a float
    if isinstance(roc_raw, str):
        try:
            roc = float(roc_raw.strip("%")) / 100
        except ValueError:
            roc = 0.0
    else:
        roc = float(roc_raw)

    max_base = (best_strategy.get("max") or {}).get("base") or {}
    ceiling = max_base.get("ceiling")
    likely = (screen_data.get("quick") or {}).get("likely_price") or 0
    name = b.get("name", "build strategy")

    if roc >= 0.20 and net >= 250_000:
        grade, why = "A", f"ROC {roc:.1%}, net ${net:,.0f} — both bars cleared"
    elif roc >= 0.15 or (ceiling and likely and ceiling >= likely):
        grade, why = "B", f"ROC {roc:.1%}, net ${net:,.0f} — strong margin"
    elif net > 0:
        grade, why = "C", f"ROC {roc:.1%}, net ${net:,.0f} — marginal"
    else:
        grade, why = "D", f"ROC {roc:.1%}, net ${net:,.0f} — does not pencil"

    return grade, f"{name}: {why}"


def _best_build_strategy(underwrite_data: dict) -> Optional[dict]:
    strategies = underwrite_data.get("strategies", [])
    builds = [s for s in strategies
              if s["key"].startswith("build")
              and (s.get("cases", {}).get("base") or {}).get("kind") == "sell"]
    if not builds:
        return None
    return max(builds, key=lambda s: (s["cases"]["base"].get("net") or 0))


def _extract_comps(comps_data: dict) -> dict:
    result = {}
    for g in comps_data.get("products", []):
        product = g.get("product") or g.get("label", "").lower().replace(" ", "_")
        if not product or not g.get("base"):
            continue
        result[product] = CompsProduct(
            low=g.get("low"),
            base=g.get("base"),
            high=g.get("high"),
            per_sf=g.get("per_sf"),
            count=g.get("n", 0),
            thin=bool(g.get("thin")),
        ).dict()
    return result


def _strategy_to_result(s: dict) -> StrategyResult:
    b = s.get("cases", {}).get("base", {})
    max_b = (s.get("max") or {}).get("base") or {}
    max_o = (s.get("max") or {}).get("owner") or {}
    roc_raw = b.get("roc") or 0
    if isinstance(roc_raw, str):
        try:
            roc_val = float(roc_raw.strip("%")) / 100
        except ValueError:
            roc_val = None
    else:
        roc_val = float(roc_raw) if roc_raw else None

    return StrategyResult(
        name=b.get("name", s["key"]),
        net=b.get("net"),
        roc=roc_val,
        gross=b.get("gross"),
        cost=b.get("cost"),
        cash_in=b.get("cash_in"),
        months=b.get("months"),
        units=b.get("units"),
        unit_sf=b.get("unit_sf"),
        max_offer_base=max_b.get("ceiling"),
        max_offer_owner=max_o.get("ceiling"),
    )


# -- routes --------------------------------------------------------------------

@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/docs")


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/analyze", response_model=AnalyzeResponse)
def analyze(body: AnalyzeRequest):
    # 1. Resolve PIN
    sys.path.insert(0, KIT)
    try:
        from hub.screen import find_pin
        pin = find_pin(body.address)
    except SystemExit as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"PIN lookup failed: {e}")

    screen_path = os.path.join(HUB, "screens", f"{pin}.json")
    comps_path = os.path.join(HUB, "comps", f"{pin}.json")
    underwrite_path = os.path.join(HUB, "underwrite", f"{pin}.json")

    # 2. Run screen (unless fresh)
    if not _fresh(screen_path):
        code, err = _run("screen", pin)
        if code:
            raise HTTPException(status_code=502, detail=f"screen failed: {err}")

    screen = _load(screen_path)
    if not screen:
        raise HTTPException(status_code=502, detail="screen produced no output")

    # 3. Check hard stops
    checks = screen.get("checks", [])
    hard_stops = [c for c in checks if c.get("status") == "stop"]
    flags = [c for c in checks if c.get("status") == "flag"]

    # 4. Run comps (unless fresh and newer than screen)
    screen_mtime = os.path.getmtime(screen_path)
    comps_mtime = os.path.getmtime(comps_path) if os.path.exists(comps_path) else 0
    if not (comps_mtime > screen_mtime and time.time() - comps_mtime < FRESH_DAYS * 86400):
        code, err = _run("comps", pin)
        if code:
            raise HTTPException(status_code=502, detail=f"comps failed: {err}")

    comps_data = _load(comps_path) or {}

    # 5. Run underwrite (unless fresh and newer than comps)
    comps_mtime2 = os.path.getmtime(comps_path) if os.path.exists(comps_path) else 0
    under_mtime = os.path.getmtime(underwrite_path) if os.path.exists(underwrite_path) else 0
    want = {"units": body.units, "sf": body.sf, "total": body.sf_mode == "total"} if (body.units or body.sf) else None
    cached = _load(underwrite_path) if os.path.exists(underwrite_path) else None
    same_build = cached is not None and _same_build(cached.get("build"), want)
    if not (same_build and under_mtime > comps_mtime2 and time.time() - under_mtime < FRESH_DAYS * 86400):
        price_arg = str(int(body.price)) if body.price else None
        extra = ["--price", price_arg] if price_arg else []
        if body.units: extra += ["--units", str(int(body.units))]
        if body.sf: extra += ["--sf", str(body.sf)] + (["--sf-total"] if body.sf_mode == "total" else [])
        code, err = _run("underwrite", pin, extra)
        if code:
            raise HTTPException(status_code=502, detail=f"underwrite failed: {err}")

    under_data = _load(underwrite_path) or {}

    # 6. Extract comps, best strategy, grade
    comps_out = _extract_comps(comps_data)
    best = _best_build_strategy(under_data)
    grade, grade_why = _grade(best, screen)
    underwriting_result = _strategy_to_result(best) if best else None

    quick = screen.get("quick") or {}

    return AnalyzeResponse(
        pin=pin,
        address=screen.get("address", body.address),
        city=screen.get("city", ""),
        zip=screen.get("zip", ""),
        zone=screen.get("zone", ""),
        likely_price=quick.get("likely_price"),
        hard_stops=hard_stops,
        flags=flags,
        comps=comps_out,
        underwriting=underwriting_result,
        grade=grade,
        grade_why=grade_why,
    )
