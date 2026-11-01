"""Data for the map's comps and underwriting in JavaScript (Unified Deal Map, build steps 5 and 6), packed for the map.

  python -m hub.js_comps_data <out dir>

Writes, as plain JSON and as gzip base64 text for the map (.gz.txt, the format the map already reads):
  sales     King County sales of houses, townhomes, teardowns and vacant lots (data/hub/sales.pkl), one array per column
  subjects  the Assessor facts hub.comps values a lot from (data/kc/target/parcels.pkl + data/hub/areas.pkl), for the target ZIPs
  results   each studied lot's comps (data/hub/comps/<pin>.json), slimmed to what the parcel card shows
  hud       HUD Small Area fair-market rents by ZIP and bedrooms (config.HUD_SAFMR)
  screens   each screened lot's screen card, slimmed to what the underwriting reads (lib/underwrite.js lotFrom), with its market value
  rates     the day's 30-year mortgage and prime rates (data/hub/rates.json) and the ZIP sale ratios that turn assessed value into a likely price
No owner or taxpayer names: none of these tables carries one."""
import base64, glob, gzip, json, os, sys
import numpy as np
import pandas as pd

from .config import DATA, HUB, HUD_SAFMR, HUD_SAFMR_SOURCE, SALE_RATIO_DEFAULT, ZIP_SALE_RATIO

KINDS = ["house", "townhome", "teardown", "vacant"]
EPOCH = pd.Timestamp("1970-01-01")


def num(a, digits=None):          # NaN -> None; whole numbers stay ints
    out = []
    for v in a:
        if v is None or (isinstance(v, float) and np.isnan(v)): out.append(None)
        elif digits is not None: out.append(round(float(v), digits))
        else: f = float(v); out.append(int(f) if f.is_integer() else f)
    return out


def flag(a): return [None if v is None or (isinstance(v, float) and np.isnan(v)) else int(bool(v)) for v in a]


def coded(a):
    words = sorted({str(v) for v in a if v is not None and not (isinstance(v, float) and np.isnan(v))})
    ix = {w: i for i, w in enumerate(words)}
    return words, [None if v is None or (isinstance(v, float) and np.isnan(v)) else ix[str(v)] for v in a]


def sales():
    S = pd.read_pickle(os.path.join(HUB, "sales.pkl")); S = S[S.kind.isin(KINDS)].reset_index(drop=True)
    areas, ar = coded(S.area.astype(str)); zones, zn = coded(S.zone)
    return dict(n=len(S), through=S.date.max().strftime("%Y-%m-%d"), kinds=KINDS, areas=areas, zones=zones,
                pin=list(S.pin), day=[int((d - EPOCH).days) for d in S.date], price=num(S.price), kind=[KINDS.index(k) for k in S.kind],
                changed=flag(S.changed), area=ar, zone=zn, lot=num(S.lot), noise=flag(S.noise), view=flag(S.view), nb=num(S.nb), sf=num(S.sf),
                beds=num(S.beds), baths=num(S.baths), yb=num(S.yb), yr_reno=num(S.yr_reno), cond=num(S.cond), grade=num(S.grade), garage=flag(S.garage),
                lat=num(S.lat), lng=num(S.lng), addr=[a if isinstance(a, str) else "" for a in S.addr])


def subjects():
    P = pd.read_pickle(os.path.join(DATA, "kc", "target", "parcels.pkl"))
    A = pd.read_pickle(os.path.join(HUB, "areas.pkl"))
    area = [str(A.get(p, "")) for p in P.index]
    areas, ar = coded(area); zones, zn = coded(P.zone)
    return dict(n=len(P), areas=areas, zones=zones, pin=list(P.index), zip=list(P.zip), city=list(P.city), lat=num(P.lat), lng=num(P.lng),
                sf=num(P.sf), lot=num(P.lot), beds=num(P.beds), baths=num(P.baths), yb=num(P.yb), yr_reno=num(P.yr_reno), cond=num(P.cond),
                grade=num(P.grade), garage=[None if g is None or (isinstance(g, float) and np.isnan(g)) else int(g > 0) for g in P.gar], noise=flag(P.noise),
                zone=zn, area=ar, assessed=num(P.av_land.fillna(0) + P.av_imps.fillna(0)), oil=flag(P.oil))


def results():
    out = {}
    for f in glob.glob(os.path.join(HUB, "comps", "*.json")):
        c = json.load(open(f, encoding="utf-8")); prods = []
        for g in c["products"]:
            if "error" in g: prods.append(dict(product=g["product"], label=g["label"], error=g["error"])); continue
            keep = {k: g.get(k) for k in ("product", "label", "low", "base", "high", "per_sf", "n", "note", "thin", "per_home", "by_home", "caution")}
            keep["subject"] = g.get("subject")
            keep["rates"] = dict(pct=dict(ln_lot=((g.get("rates") or {}).get("pct") or {}).get("ln_lot", 0)))     # the lot-size rate the underwriting uses
            keep["comps"] = [{k: r.get(k) for k in ("pin", "addr", "lat", "lng", "date", "price", "mi", "sf", "lot", "yb", "beds", "baths", "adjusted", "flags", "kind", "zone", "per_sf", "per_home")}
                             for r in g.get("comps") or []]
            rn = g.get("rents") or {}
            keep["rents"] = {k: rn.get(k) for k in ("n", "low", "base", "high", "zestimate", "hud")} if rn else None
            li = g.get("listings") or {}
            keep["listings"] = {k: li.get(k) for k in ("n", "low_ask", "high_ask", "median_ask_sf", "ceiling", "pulled")} if li else None
            prods.append(keep)
        out[c["pin"]] = dict(as_of=c["as_of"], sales_through=c.get("sales_through"), area=c.get("area"), location=dict(base=c["location"]["base"], r2=c["location"]["r2"], n=c["location"]["n"]),
                             products=prods)
    return out


def screens():
    out = {}
    for f in glob.glob(os.path.join(HUB, "screens", "*.json")):
        sc = json.load(open(f, encoding="utf-8")); pin = sc["pin"]; dp = os.path.join(HUB, "deals", f"{pin}.json")
        offer = (json.load(open(dp, encoding="utf-8")).get("offer") or {}) if os.path.exists(dp) else {}
        out[pin] = dict(pin=pin, address=sc["address"], city=sc["city"], zone=sc["zone"], facts={k: sc["facts"].get(k) for k in ("lot_sf", "house_sf", "condition", "year_built", "oil_heat")},
                        rules={k: sc["rules"].get(k) for k in ("homes", "split_lots", "lot_sf", "notes")}, quick=dict(likely_price=sc["quick"].get("likely_price")),
                        site={k: (sc.get("site") or {}).get(k) for k in ("corner", "link_ft")},
                        checks=[dict(check=c["check"], status=c["status"], detail=c["detail"] if c["check"] == "Large trees" else "") for c in sc["checks"]],
                        call=sc.get("call"), market=offer.get("market"), values=offer.get("values"))
    return out


def rates():
    rt = json.load(open(os.path.join(HUB, "rates.json")))
    return dict(r30=rt["MORTGAGE30US"]["pct"] / 100, prime=rt["DPRIME"]["pct"] / 100, r30_date=rt["MORTGAGE30US"]["date"], prime_date=rt["DPRIME"]["date"],
                zip_ratio=ZIP_SALE_RATIO, ratio_default=SALE_RATIO_DEFAULT)


def write(out, name, obj):
    raw = json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    open(os.path.join(out, name + ".json"), "wb").write(raw)
    open(os.path.join(out, name + ".gz.txt"), "w").write(base64.b64encode(gzip.compress(raw, 9, mtime=0)).decode("ascii"))
    return len(raw), os.path.getsize(os.path.join(out, name + ".gz.txt"))


if __name__ == "__main__":
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    hud = dict(source=HUD_SAFMR_SOURCE, rents={z: {str(b): r for b, r in v.items()} for z, v in HUD_SAFMR.items()})
    for name, obj in (("sales", sales()), ("subjects", subjects()), ("results", results()), ("hud", hud), ("screens", screens()), ("rates", rates())):
        a, b = write(out, name, obj); print(f"{name:9} {a:>12,} bytes json, {b:>11,} gz.txt")
