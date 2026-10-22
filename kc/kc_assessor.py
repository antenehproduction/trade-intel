"""Countywide new residential construction from King County Assessor extracts (2017-2026).

Inputs  (data/kc_assessor/csv/): EXTR_PermitHistory_V, EXTR_PermitDetailHistory_V, EXTR_ResBldg, EXTR_Parcel, EXTR_RPSale
Outputs (data/kc/):
  kc_newbuild.csv     one row per residential building with YrBuilt >= 2017 (units, sqft, grade, jurisdiction, zoning,
                      lot size, new-construction permit, first sale after completion: price, date, $/sf, seller entity)
  kc_permits_new.csv  every "Building, New" permit issued 2017+ with address and description
  kc_builders.csv     seller entities (LLC/INC/builder names) that sold new homes, with counts, jurisdictions, $/sf
  kc_jurisdictions.csv per-jurisdiction rollup
Individual names are never written: sellers/buyers that are people are dropped (RCW 42.56.070(9)).
Run with cwd = kit dir (trade-intel)."""
import os, re
import numpy as np, pandas as pd

SRC, OUT = "data/kc_assessor/csv/", "data/kc/"
os.makedirs(OUT, exist_ok=True)
YEAR0 = 2017
R = lambda f, **kw: pd.read_csv(SRC + f, dtype=str, encoding="latin-1", **kw)
pin = lambda df: df.Major.str.strip().str.zfill(6) + df.Minor.str.strip().str.zfill(4)

ENTITY = re.compile(r"\b(LLC|L L C|INC|CORP|CORPORATION|CO\b|COMPANY|LP|LLP|PLLC|LTD|TRUST\b(?!EE)|HOMES?|BUILDERS?|BUILDING|"
                    r"CONSTRUCTION|DEVELOPMENT|DEVELOPERS?|INVESTMENTS?|PROPERTIES|PARTNERS|HOLDINGS|VENTURES|GROUP|COMMUNITIES|"
                    r"RESIDENTIAL|REALTY|ENTERPRISES|CAPITAL|ASSOCIATES|LAND|ESTATES|CUSTOM|DESIGN)\b")
NOT_BUILDER = re.compile(r"\b(BANK|MORTGAGE|FEDERAL NATIONAL|FANNIE|FREDDIE|SECRETARY OF|HUD|COUNTY|CITY OF|STATE OF|"
                         r"HOUSING AUTHORITY|ESTATE OF|LIVING TRUST|FAMILY TRUST|REVOCABLE|TRUSTEE|RELOCATION|CARTUS|SIRVA|"
                         r"OPENDOOR|OFFERPAD|REDFIN|ZILLOW)\b")


def norm_entity(n):
    n = re.sub(r"\s+", " ", str(n or "").upper().replace(".", "").replace(",", " ")).strip()
    n = re.sub(r"\bL L C\b", "LLC", n)
    return n


def is_builder_entity(n):
    return isinstance(n, str) and bool(n) and bool(ENTITY.search(n)) and not NOT_BUILDER.search(n)


# ---------- parcels: jurisdiction, zoning, lot ----------
par = R("EXTR_Parcel.csv", usecols=["Major", "Minor", "DistrictName", "CurrentZoning", "PresentUse", "SqFtLot", "PropType",
                                    "Topography", "PcntUnusable", "PlatName"])
par["pin"] = pin(par)
par = par.drop_duplicates("pin").set_index("pin")
par["jurisdiction"] = par.DistrictName.str.strip().str.title().replace({"King County": "Unincorporated King County"})
par["zoning"] = par.CurrentZoning.str.strip()
par["lot_sqft"] = pd.to_numeric(par.SqFtLot, errors="coerce")

# ---------- residential buildings built 2017+ ----------
rb = R("EXTR_ResBldg.csv", usecols=["Major", "Minor", "BldgNbr", "NbrLivingUnits", "Address", "ZipCode", "Stories", "BldgGrade",
                                    "SqFtTotLiving", "SqFtGarageAttached", "SqFtGarageBasement", "Bedrooms", "BathFullCount",
                                    "Bath3qtrCount", "BathHalfCount", "YrBuilt", "PcntComplete"])
rb["pin"] = pin(rb)
for c in ["NbrLivingUnits", "Stories", "BldgGrade", "SqFtTotLiving", "SqFtGarageAttached", "SqFtGarageBasement", "Bedrooms",
          "BathFullCount", "Bath3qtrCount", "BathHalfCount", "YrBuilt", "PcntComplete"]:
    rb[c] = pd.to_numeric(rb[c], errors="coerce")
rb = rb[rb.YrBuilt >= YEAR0].copy()
rb["baths"] = rb.BathFullCount + .75 * rb.Bath3qtrCount + .5 * rb.BathHalfCount
rb["address"] = rb.Address.str.strip()

# ---------- permits ----------
ph = R("EXTR_PermitHistory_V.csv")
ph["pin"] = pin(ph)
ph["issued"] = pd.to_datetime(ph.IssueDate, errors="coerce")
ph["value"] = pd.to_numeric(ph.PermitVal, errors="coerce")
pd_ = R("EXTR_PermitDetailHistory_V.csv")
det = pd_.pivot_table(index="PermitNbr", columns="PermitItem", values="ItemValue", aggfunc="first")
det = det.rename(columns={"8": "permit_address", "12": "permit_desc", "1": "permit_applicant", "56": "permit_worktype"})
keep = [c for c in ["permit_address", "permit_desc", "permit_applicant", "permit_worktype"] if c in det.columns]
ph = ph.merge(det[keep], left_on="PermitNbr", right_index=True, how="left")
new = ph[(ph.PermitType.str.strip() == "Building, New") & (ph.issued.dt.year >= YEAR0)].copy()
new["jurisdiction"] = new.pin.map(par.jurisdiction)
new["zoning"] = new.pin.map(par.zoning)
new["permit_desc"] = new.permit_desc.fillna("").str.replace("&amp;", "&").str.strip(" ,")
new[["pin", "PermitNbr", "issued", "value", "PermitStatus", "PcntComplete", "jurisdiction", "zoning", "permit_address",
     "permit_desc"]].to_csv(OUT + "kc_permits_new.csv", index=False)
first_new = new.sort_values("issued").drop_duplicates("pin").set_index("pin")

# ---------- sales: first arm's-length sale after completion ----------
cols = ["Major", "Minor", "DocumentDate", "SalePrice", "SellerName", "BuyerName", "PrincipalUse", "SaleInstrument",
        "SaleReason", "PropertyType"]
chunks = []
for ch in pd.read_csv(SRC + "EXTR_RPSale.csv", dtype=str, encoding="latin-1", usecols=cols, chunksize=500_000):
    ch["date"] = pd.to_datetime(ch.DocumentDate, format="%m/%d/%Y", errors="coerce")
    ch = ch[ch.date.dt.year >= YEAR0]
    ch["price"] = pd.to_numeric(ch.SalePrice, errors="coerce")
    ch = ch[ch.price > 50_000]
    chunks.append(ch)
sl = pd.concat(chunks)
sl["pin"] = pin(sl)
sl = sl[sl.pin.isin(set(rb.pin))]
sl["seller"] = sl.SellerName.map(norm_entity)
sl["buyer_is_entity"] = sl.BuyerName.map(lambda n: is_builder_entity(norm_entity(n)))
yb = rb.groupby("pin").YrBuilt.min()
sl["yb"] = sl.pin.map(yb)
sl = sl[sl.date.dt.year >= sl.yb - 1].sort_values("date")
# land purchase by the builder (before completion, often low price) is excluded by preferring sales on/after YrBuilt with
# a seller entity; the "first retail sale" is the first sale where the buyer is not an entity
retail = sl[~sl.buyer_is_entity].drop_duplicates("pin").set_index("pin")

# ---------- assemble one row per building ----------
rb["jurisdiction"] = rb.pin.map(par.jurisdiction)
rb["zoning"] = rb.pin.map(par.zoning)
rb["lot_sqft"] = rb.pin.map(par.lot_sqft)
rb["permit"] = rb.pin.map(first_new.PermitNbr)
rb["permit_issued"] = rb.pin.map(first_new.issued)
rb["permit_value"] = rb.pin.map(first_new.value)
rb["permit_desc"] = rb.pin.map(first_new.permit_desc)
rb["sale_date"] = rb.pin.map(retail.date)
rb["sale_price"] = rb.pin.map(retail.price)
seller = rb.pin.map(retail.seller)
rb["builder_seller"] = seller.where(seller.map(is_builder_entity))  # individuals dropped
bldgs_per_pin = rb.groupby("pin").BldgNbr.transform("count")
rb["sale_psf"] = np.where((bldgs_per_pin == 1) & (rb.SqFtTotLiving > 400), rb.sale_price / rb.SqFtTotLiving, np.nan)
rb["product"] = np.select([rb.NbrLivingUnits >= 2, bldgs_per_pin > 1, rb.lot_sqft < 2600],
                          ["Duplex / multi-unit bldg", "Multiple homes on parcel", "Townhome / small-lot"], "Detached house")
out = rb.rename(columns={"YrBuilt": "yr_built", "NbrLivingUnits": "units", "SqFtTotLiving": "sqft", "BldgGrade": "grade",
                         "Bedrooms": "beds", "Stories": "stories", "ZipCode": "zip"})
out = out[["pin", "BldgNbr", "address", "zip", "jurisdiction", "zoning", "lot_sqft", "yr_built", "units", "sqft", "beds", "baths",
           "stories", "grade", "product", "permit", "permit_issued", "permit_value", "permit_desc", "sale_date", "sale_price",
           "sale_psf", "builder_seller"]]
out.to_csv(OUT + "kc_newbuild.csv", index=False)

# ---------- builders ----------
b = out.dropna(subset=["builder_seller"])
bld = b.groupby("builder_seller").agg(homes=("pin", "count"), jurisdictions=("jurisdiction", lambda s: "; ".join(s.value_counts().index[:4])),
                                      first=("sale_date", "min"), last=("sale_date", "max"), median_price=("sale_price", "median"),
                                      median_psf=("sale_psf", "median"), median_sqft=("sqft", "median")).sort_values("homes", ascending=False)
bld.round(0).to_csv(OUT + "kc_builders.csv")

# ---------- jurisdictions ----------
j = out.groupby("jurisdiction").agg(new_buildings=("pin", "count"), units=("units", "sum"), median_sqft=("sqft", "median"),
                                    sold=("sale_price", "count"), median_price=("sale_price", "median"),
                                    median_psf=("sale_psf", "median"), builder_identified=("builder_seller", "count"))
j["new_bldg_permits_2017+"] = new.groupby("jurisdiction").pin.count()
j.sort_values("new_buildings", ascending=False).round(0).to_csv(OUT + "kc_jurisdictions.csv")
print("buildings", len(out), "| permits", len(new), "| sold", out.sale_price.notna().sum(), "| builder identified",
      out.builder_seller.notna().sum(), "| builders", len(bld))
print(j.sort_values("new_buildings", ascending=False).head(45).round(0).to_string())
print(bld.head(25).round(0).to_string())
