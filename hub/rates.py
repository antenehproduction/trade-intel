"""Live rates from FRED (Federal Reserve Bank of St. Louis). Uses the public CSV download, so no key is needed;
set FRED_API_KEY in .env later for the JSON API. Cached for one day in data/hub/rates.json."""
import csv, io, json, os, time
import requests
from .config import HUB, UA

SERIES = {"MORTGAGE30US": "30-year fixed mortgage (Freddie Mac weekly)", "DPRIME": "Bank prime rate", "SOFR": "Secured overnight financing rate"}


def rates(max_age_h=24):
    path = os.path.join(HUB, "rates.json")
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age_h * 3600: return json.load(open(path))
    out = {}
    for sid, label in SERIES.items():
        try:
            txt = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": sid}, headers=UA, timeout=30).text
            rows = [r for r in csv.reader(io.StringIO(txt))][1:]
            rows = [r for r in rows if len(r) == 2 and r[1] not in ("", ".")]
            out[sid] = dict(label=label, date=rows[-1][0], pct=float(rows[-1][1]), source=f"https://fred.stlouisfed.org/series/{sid}")
        except Exception as e:
            out[sid] = dict(label=label, error=str(e)[:120])
    os.makedirs(HUB, exist_ok=True); json.dump(out, open(path, "w"), indent=1)
    return out


if __name__ == "__main__":
    for k, v in rates().items(): print(k, v)
