"""Classify permits, roll up to firms (by role), and score qualification 0-100.

Usage: python score.py --permits data/permits.csv --trades data/trade_permits.csv --out data/scorecard.xlsx
Roles: 'applicant' on the building permit is usually the architect, designer,
engineer or permit expediter; 'contractor' is the GC of record. Trade permits
(MOP/FIR/WWU/ROW/ELE) give the subcontractor bench for each project.
"""
import argparse, re, os
import pandas as pd, yaml

CFG = yaml.safe_load(open(os.path.join(os.path.dirname(__file__), "config.yaml")))
SUFFIX = re.compile(r"\b(LLC|INC|CORP|CO|PLLC|LTD|THE)\b|[.,]")


def norm(s):
    return re.sub(r"\s+", " ", SUFFIX.sub("", str(s or "").upper())).strip()


WORDS = dict(ONE=1, TWO=2, THREE=3, FOUR=4, FIVE=5, SIX=6, SEVEN=7, EIGHT=8, NINE=9, TEN=10)


def units(desc):
    d = str(desc or "").upper()
    m = re.search(r"(\d+)\s*-?\s*(UNIT|APT|TOWN)", d)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(" + "|".join(WORDS) + r")\b\s*-?\s*(UNIT|NEW|TOWN|ATTACHED)", d)
    return WORDS[m.group(1)] if m else None


def category(row):
    d, pre = str(row.get("description", "")).upper(), str(row["permit"])[:3]
    c = CFG["classify"]
    if any(k in d for k in c["dadu"]):
        return "DADU"
    if any(k in d for k in c["adu"]):
        return "ADU"
    if pre == "TWN":
        return "TOWNHOUSE"
    if pre == "MFR" and "NEW CONSTRUCTION" in str(row.get("subtype", "")).upper():
        return "SMALL MULTIFAMILY"
    if pre == "SFR" and any(k in d for k in c["ground_up_sfr"]) and not any(k in d for k in c["exclude"]):
        return "NEW SFR"
    return None


def outcome(status):
    s = str(status).upper()
    st = CFG["status"]
    if any(k in s for k in st["completed"]):
        return "completed"
    if any(k in s for k in st["failed"]):
        return "failed"
    if any(k in s for k in st["stalled"]):
        return "stalled"
    return "active"


def rollup(df, role):
    df = df.assign(firm=df[role].map(norm)).query("firm not in ['', 'TBD', 'OWNER', 'NAN']")
    g = df.groupby("firm")
    out = pd.DataFrame({
        "permits": g.size(), "projects": g["parcel"].nunique(),
        "completed": g["outcome"].apply(lambda s: (s == "completed").sum()),
        "failed_or_expired": g["outcome"].apply(lambda s: (s == "failed").sum()),
        "stalled": g["outcome"].apply(lambda s: (s == "stalled").sum()),
        "active": g["outcome"].apply(lambda s: (s == "active").sum()),
        "avg_resubmittals": g.apply(lambda x: x.loc[x["reviews"] > 0, "resubmittals"].mean()),
        "median_days_to_issue": g["days_to_issue"].median(),
        "insp_fail_pct": g.apply(lambda x: x["insp_fail"].sum() / x["inspections"].sum() if x["inspections"].sum() else None),
        "last_applied": g["applied_dt"].max().dt.year,
        "categories": g["category"].apply(lambda s: ", ".join(sorted(set(s.dropna())))),
    }).reset_index()
    out.insert(1, "role", role)
    return out.sort_values(["projects", "permits"], ascending=False)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--permits", required=True)
    ap.add_argument("--trades")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    df = pd.read_csv(a.permits)
    df["category"] = df.apply(category, axis=1)
    df["units"] = df["description"].map(units)
    df = df[df["category"].notna() & ~(df["units"] >= CFG["max_units"] + 1)]
    df["outcome"] = df["status"].map(outcome)
    df["applied_dt"] = pd.to_datetime(df["applied"], errors="coerce")
    df["days_to_issue"] = (pd.to_datetime(df["issued"], errors="coerce") - df["applied_dt"]).dt.days
    for c in ["reviews", "resubmittals", "inspections", "insp_fail"]:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
    firms = pd.concat([rollup(df, "applicant"), rollup(df, "contractor")])
    with pd.ExcelWriter(a.out) as xw:
        firms.to_excel(xw, sheet_name="Firms", index=False)
        df.to_excel(xw, sheet_name="Permits", index=False)
        if a.trades:
            t = pd.read_csv(a.trades)
            t["trade"] = t["permit"].str[:3].map(CFG["trade_prefixes"])
            t = t[t["trade"].notna()]
            t.assign(firm=t["contractor"].map(norm)).groupby(["trade", "firm"]).agg(
                permits=("permit", "size"), projects=("parcel", "nunique"),
                last=("applied", "max")).reset_index().sort_values(["trade", "projects"], ascending=[True, False]
            ).to_excel(xw, sheet_name="Trades", index=False)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
