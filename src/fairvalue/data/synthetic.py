"""Offline synthetic dataset written in the exact native formats of every official source.

It exists so that tests, CI and ``make demo`` exercise the *same* readers, cleaning rules, feature code and
pipeline as a real run, in about 10 seconds and without a network. Nothing here imitates a real place: districts
are called ZA1, ZB2, ... and the local authorities are invented.

What is written under ``paths.raw`` (file names come from ``sources.files``):

    ppd/pp-<year>.csv            Price Paid Data (no header, 16 quoted columns), with planted defects
    codepoint/Data/CSV/*.csv     Code-Point Open (live postcodes only)
    lookup/pcd_lookup.csv        ONS postcode lookup (terminated postcodes included; some Welsh rows)
    imd/imd2025_file7.csv        deprivation scores per LSOA
    rents/prms.xlsx, pipr.xlsx   ONS rent quartiles and rent index
    epc/certificates.csv         EPC certificates for most properties, addresses written in assessor styles
    epc_golden.csv               true (certificate, sale address) pairs, to measure matching precision/recall

Planted defects, one per cleaning rule, so the provenance log has something to catch: missing postcodes,
postcodes outside England or the load ring, superseded and deleted record versions, out-of-window dates,
non-residential types, duplicate sales, category B sales, prices outside hard limits, robust outliers, sales
beyond the training ring and terminated postcodes.

The price process is simple and known: a market trend per local authority, location and deprivation effects,
and floor area (so EPC features carry real signal), plus noise.
"""

from __future__ import annotations

import csv
import logging
import shutil
import time
from pathlib import Path

import numpy as np
import pandas as pd

from fairvalue.config import Config
from fairvalue.data.cleaning import make_address_key
from fairvalue.data.epc_match import simulate_epc_address

log = logging.getLogger(__name__)

BASE_MONTH = pd.Timestamp("2016-01-01")
LAD_NAMES = ["Northbury", "Eastham", "Southgate Vale", "Westmere", "Ashdown", "Brookfield", "Calder Hill", "Dunmore",
             "Elmstead", "Fairholme", "Grantley", "Hollin"]
STREET_WORDS = ["ROSE", "OAK", "MILL", "CHURCH", "HIGH", "STATION", "PARK", "VICTORIA", "KINGS", "QUEENS", "MEADOW",
                "ORCHARD", "ELM", "BIRCH", "CEDAR", "LAKE", "HILL", "NORTH", "SOUTH", "BRIDGE", "CHAPEL", "MANOR"]
STREET_SUFFIX = ["ROAD", "STREET", "AVENUE", "CLOSE", "LANE", "COURT", "GARDENS", "DRIVE"]
BUILDING_NAMES = ["PETTIFOR COURT", "ALDER HOUSE", "BRIDGE POINT", "KESTREL HOUSE", "MARLOWE COURT", "THE LIMES"]
AGE_BANDS = [("England and Wales: before 1900", 1890), ("England and Wales: 1900-1929", 1915),
             ("England and Wales: 1930-1949", 1940), ("England and Wales: 1950-1966", 1958),
             ("England and Wales: 1967-1975", 1971), ("England and Wales: 1976-1982", 1979),
             ("England and Wales: 1983-1990", 1987), ("England and Wales: 1991-1995", 1993),
             ("England and Wales: 1996-2002", 1999), ("England and Wales: 2003-2006", 2005),
             ("England and Wales: 2007 onwards", 2007)]
TYPE_EFFECT = {"D": 0.75, "S": 0.40, "T": 0.28, "F": 0.0}
TYPE_AREA = {"D": 150.0, "S": 110.0, "T": 92.0, "F": 63.0}  # median floor area, m2
SALE_RATE = {"D": 0.15, "S": 0.17, "T": 0.19, "F": 0.24}  # sales per property per year
END_OF_DATA = pd.Timestamp("2026-08-31")
FRACTION_OF_AUGUST_REGISTERED = 1 / 3


# ---------------------------------------------------------------------------
# The world: districts, postcodes, properties
# ---------------------------------------------------------------------------
def _build_districts(cfg: Config, rng: np.random.Generator) -> pd.DataFrame:
    n = int(cfg["synthetic"]["n_districts"])
    n_in, n_ring = round(0.65 * n), round(0.2 * n)
    n_far = n - n_in - n_ring
    dist = np.concatenate([np.linspace(4, 46, n_in), np.linspace(53, 67, n_ring), np.linspace(76, 96, n_far)])
    dist = dist + rng.uniform(-1.0, 1.0, n)
    bearing = rng.uniform(0, 2 * np.pi, n)
    c = cfg["catchment"]
    order = np.argsort(bearing)  # neighbouring districts share a local authority
    lad_idx = np.empty(n, int)
    lad_idx[order] = np.arange(n) // 3
    n_lad = lad_idx.max() + 1
    d = pd.DataFrame({
        "district": [f"Z{chr(65 + i // 9)}{i % 9 + 1}" for i in range(n)],
        "dist_km": dist,
        "easting": c["easting"] + dist * 1000 * np.sin(bearing),
        "northing": c["northing"] + dist * 1000 * np.cos(bearing),
        "lad_idx": lad_idx,
        "district_effect": rng.normal(0, 0.12, n),
        "weight": np.where(dist <= 50, 1.0, np.where(dist <= 70, 0.8, 0.5)),
    })
    d["lad"] = [f"E09{k + 1:06d}" if k < n_lad // 2 else f"E07{k + 1:06d}" for k in d["lad_idx"]]
    d["lad_name"] = [LAD_NAMES[k % len(LAD_NAMES)] for k in d["lad_idx"]]
    d["deprivation"] = np.clip(36 - 0.4 * dist + rng.normal(0, 6, n), 3, None)
    return d


def _random_unit_codes(rng: np.random.Generator, count: int, taken: set[str]) -> list[str]:
    letters = np.array(list("ABDEFGHJLNPQRSTUWXYZ"))
    out: list[str] = []
    while len(out) < count:
        code = "".join(rng.choice(letters, 2))
        if code not in taken:
            taken.add(code)
            out.append(code)
    return out


def _build_postcodes(districts: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for d in districts.itertuples():
        for s in range(1, 4):
            sector = f"{d.district} {s}"
            centre_e, centre_n = d.easting + rng.normal(0, 1500), d.northing + rng.normal(0, 1500)
            streets = [f"{w} {suffix}" for w, suffix in zip(
                rng.choice(STREET_WORDS, 3, replace=False), rng.choice(STREET_SUFFIX, 3), strict=False)]
            for unit in _random_unit_codes(rng, 8, set()):
                rows.append({"postcode": f"{sector}{unit}", "sector": sector, "district": d.district,
                             "easting": round(centre_e + rng.normal(0, 300)),
                             "northing": round(centre_n + rng.normal(0, 300)),
                             "street": None if rng.random() < 0.04 else str(rng.choice(streets))})
    pc = pd.DataFrame(rows).merge(
        districts[["district", "lad", "lad_name", "lad_idx", "district_effect", "deprivation", "dist_km"]], on="district")
    pc["terminated"] = rng.random(len(pc)) < 0.06
    # A few live postcodes are newer than the ONS lookup: Code-Point has them, the lookup does not.
    newest = pc.index[(~pc["terminated"]) & (pc["dist_km"] <= 45)].to_numpy()
    pc["in_lookup"] = True
    pc.loc[rng.choice(newest, 6, replace=False), "in_lookup"] = False
    # One whole sector is terminated in two districts, so the district centroid fallback is exercised.
    for dname in districts["district"].iloc[[1, 2]]:
        pc.loc[pc["sector"] == f"{dname} 3", "terminated"] = True
    pc["sector_effect"] = pc["sector"].map(dict(zip(pc["sector"].unique(), rng.normal(0, 0.06, pc["sector"].nunique()), strict=False)))
    pc["postcode_effect"] = rng.normal(0, 0.04, len(pc))
    pc["lsoa"] = [f"E01{(i // 4) + 1:06d}" for i in range(len(pc))]
    return pc


def _build_lsoa(pc: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    lsoa = pc.groupby("lsoa").agg(deprivation=("deprivation", "first")).reset_index()
    score = lsoa["deprivation"].to_numpy() * np.exp(rng.normal(0, 0.3, len(lsoa)))
    lsoa["imd_score"] = score
    lsoa["imd_income"] = np.clip(score / 110 + rng.normal(0, 0.02, len(lsoa)), 0.01, 0.9)
    lsoa["imd_employment"] = np.clip(score / 140 + rng.normal(0, 0.02, len(lsoa)), 0.01, 0.9)
    lsoa["imd_education"] = np.clip(score * 1.1 + rng.normal(0, 3, len(lsoa)), 0.1, None)
    lsoa["imd_health"] = (score - 20) / 12 + rng.normal(0, 0.3, len(lsoa))
    lsoa["imd_crime"] = (score - 20) / 14 + rng.normal(0, 0.4, len(lsoa))
    lsoa["imd_barriers"] = np.clip(22 + rng.normal(0, 8, len(lsoa)), 2, None)
    lsoa["imd_living_env"] = np.clip(score * 0.8 + rng.normal(0, 5, len(lsoa)), 0.1, None)
    lsoa["imd_decile"] = 1 + np.floor(10 * (-score).argsort().argsort() / len(lsoa)).astype(int)  # 1 = most deprived
    return lsoa


def _build_properties(cfg: Config, pc: pd.DataFrame, lsoa: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    n_props = int(cfg["synthetic"]["n_properties"])
    weights = np.where(pc["dist_km"] <= 50, 1.0, np.where(pc["dist_km"] <= 70, 0.8, 0.5))
    per_pc = rng.multinomial(n_props, weights / weights.sum())
    imd = lsoa.set_index("lsoa")["imd_score"]
    rows = []
    for p, count in zip(pc.itertuples(), per_pc, strict=False):
        dens = float(np.clip(1 - p.dist_km / 60, 0.1, 0.95))
        probs = np.array([0.2 * (1 - dens) + 0.03, 0.3 * (1 - dens) + 0.1, 0.35, 0.15 + 0.6 * dens])
        types = rng.choice(["D", "S", "T", "F"], count, p=probs / probs.sum())
        n_flats = int((types == "F").sum())
        bld = [(str(rng.integers(1, 120)) if rng.random() < 0.7 else str(rng.choice(BUILDING_NAMES)))
               for _ in range(max(1, -(-n_flats // 8)))]
        house_numbers = iter(rng.permutation(np.arange(1, 90)).tolist())
        flat_no = 0
        for t in types:
            if t == "F":
                b = bld[flat_no // 8]
                flat_no += 1
                paon, saon = b, f"FLAT {(flat_no - 1) % 8 + 1}"
            else:
                paon = str(next(house_numbers)) + ("A" if rng.random() < 0.04 else "")
                if t == "D" and rng.random() < 0.15:
                    paon = f"THE {str(rng.choice(['OAKS', 'LAURELS', 'GABLES', 'COPSE']))}"
                saon = None
            area = TYPE_AREA[t] * float(np.exp(rng.normal(0, 0.28 if t == "F" else 0.22)))
            band, year = AGE_BANDS[int(rng.integers(len(AGE_BANDS)))]
            rows.append({
                "postcode": p.postcode, "sector": p.sector, "district": p.district, "lad": p.lad, "street": p.street,
                "saon": saon, "paon": paon, "property_type": t,
                "tenure": ("L" if rng.random() < 0.93 else "F") if t == "F" else ("F" if rng.random() < 0.97 else "L"),
                "floor_area": round(area, 1), "rooms": int(np.clip(round(area / 24) + 1, 1, 10)),
                "age_band": band, "age_year": year,
                "rating": "ABCDEFG"[int(np.clip(round(3.6 + (1960 - year) / 70 + rng.normal(0, 0.9)), 0, 6))],
                "location_value": (p.sector_effect + p.postcode_effect + p.district_effect
                                   - 0.012 * p.dist_km - 0.004 * float(imd.get(p.lsoa, 20.0))),
                "lad_idx": p.lad_idx, "terminated": p.terminated,
            })
    props = pd.DataFrame(rows)
    props["pid"] = np.arange(len(props))
    lad_effect = rng.normal(0, 0.10, props["lad_idx"].max() + 1)
    props["base_value"] = (12.5 + props["property_type"].map(TYPE_EFFECT) + lad_effect[props["lad_idx"]]
                           + props["location_value"]
                           + 0.8 * np.log(props["floor_area"] / props["property_type"].map(TYPE_AREA))
                           - np.where(props["tenure"] == "L", 0.03, 0.0))
    props["address_key"] = make_address_key(props["saon"], props["paon"], props["street"], props["postcode"]).to_numpy()
    return props


# ---------------------------------------------------------------------------
# Sales and planted defects
# ---------------------------------------------------------------------------
def _trend(t_months: np.ndarray, slope: np.ndarray) -> np.ndarray:
    """Market level over time: drift, a slow cycle, a dip (a rate shock) and a local-authority slope."""
    return (0.0045 * t_months + 0.05 * np.sin(2 * np.pi * t_months / 72) + slope * t_months
            - 0.04 * np.exp(-((t_months - 86) / 5) ** 2))


def _simulate_sales(cfg: Config, props: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    span_days = (END_OF_DATA - BASE_MONTH).days
    counts = rng.poisson(props["property_type"].map(SALE_RATE).to_numpy() * span_days / 365.25)
    pid = np.repeat(props["pid"].to_numpy(), counts)
    day = rng.integers(0, span_days + 1, len(pid))
    sales = pd.DataFrame({"pid": pid, "day": day}).sort_values(["pid", "day"], kind="stable")
    keep, last_pid, last_day = np.zeros(len(sales), bool), -1, -10_000
    for i, (p, d) in enumerate(zip(sales["pid"].to_numpy(), sales["day"].to_numpy(), strict=False)):
        if p != last_pid or d - last_day >= 60:  # a home does not sell twice within two months
            keep[i], last_pid, last_day = True, p, d
    sales = sales[keep].reset_index(drop=True)
    sales["date"] = BASE_MONTH + pd.to_timedelta(sales["day"], unit="D")
    # Registration lag: the last month is only partly registered when the file was cut.
    aug = (sales["date"] >= "2026-08-01").to_numpy()
    sales = sales[~aug | (rng.random(len(sales)) < FRACTION_OF_AUGUST_REGISTERED)].reset_index(drop=True)

    p = props.set_index("pid")
    slope = rng.normal(0, 0.0008, props["lad_idx"].max() + 1)
    t = (sales["day"].to_numpy() / 30.44)
    new_build = rng.random(len(sales)) < 0.06
    lad_idx = p.loc[sales["pid"], "lad_idx"].to_numpy()
    log_price = (p.loc[sales["pid"], "base_value"].to_numpy() + _trend(t, slope[lad_idx]) + 0.07 * new_build
                 + rng.normal(0, 0.085, len(sales)))
    sales["price"] = np.round(np.exp(log_price), -2).astype(np.int64)
    sales["new_build"] = np.where(new_build, "Y", "N")
    sales["category"] = np.where(rng.random(len(sales)) < 0.08, "B", "A")
    cat_b = (sales["category"] == "B").to_numpy()
    sales.loc[cat_b, "price"] = np.round(sales.loc[cat_b, "price"] * np.exp(rng.normal(0, 0.3, cat_b.sum())), -2).astype(np.int64)
    # Robust outliers: a believable-looking sale priced far from its neighbours.
    out = rng.random(len(sales)) < 0.006
    sales.loc[out, "price"] = np.round(sales.loc[out, "price"] * np.exp(rng.choice([-1, 1], out.sum()) * rng.uniform(1.2, 2.0, out.sum())), -2).astype(np.int64)
    # Prices outside the hard limits (typing slips, non-market transfers).
    hard = rng.random(len(sales)) < 0.004
    sales.loc[hard, "price"] = rng.choice([1500, 7000, 45_000_000], hard.sum())
    return sales


def _transaction_ids(rng: np.random.Generator, n: int) -> list[str]:
    a, b, c, d = (rng.integers(0, 16 ** k, n) for k in (8, 4, 4, 4))
    e = rng.integers(0, 16 ** 12, n)
    return [f"{{{w:08X}-{x:04X}-{y:04X}-{z:04X}-{v:012X}}}" for w, x, y, z, v in zip(a, b, c, d, e, strict=False)]


def _ppd_rows(sales: pd.DataFrame, props: pd.DataFrame, lad_names: dict, rng: np.random.Generator) -> pd.DataFrame:
    p = props.set_index("pid").loc[sales["pid"]]
    n = len(sales)
    df = pd.DataFrame({
        "transaction_id": _transaction_ids(rng, n), "price": sales["price"].to_numpy(),
        "date": sales["date"].to_numpy(), "postcode": p["postcode"].to_numpy(),
        "property_type": p["property_type"].to_numpy(), "new_build": sales["new_build"].to_numpy(),
        "tenure": p["tenure"].to_numpy(), "paon": p["paon"].to_numpy(), "saon": p["saon"].to_numpy(),
        "street": p["street"].to_numpy(), "locality": "", "town": "SYNTHTOWN",
        "district": p["lad"].map(lad_names).to_numpy(), "county": "SYNTHSHIRE",
        "category": sales["category"].to_numpy(), "status": "A",
    })
    df["year"] = df["date"].dt.year
    # Non-residential rows, missing postcodes and postcodes that exist nowhere.
    df.loc[rng.random(n) < 0.01, "property_type"] = "O"
    df.loc[rng.random(n) < 0.004, "postcode"] = ""
    unknown = rng.random(n) < 0.003
    df.loc[unknown, "postcode"] = "ZZ9 9ZZ"
    # Duplicate sales: the same address, date and price registered under a second transaction id.
    dups = df[rng.random(n) < 0.01].copy()
    dups["transaction_id"] = _transaction_ids(rng, len(dups))
    # Record versions: a later 'C' change supersedes the original, a 'D' record deletes it.
    changed = df[rng.random(n) < 0.006].copy()
    changed["status"] = "C"
    changed["price"] = np.round(changed["price"] * rng.uniform(0.97, 1.03, len(changed)), -2).astype(np.int64)
    deleted = df[rng.random(n) < 0.003].copy()
    deleted["status"] = "D"
    # Sales dated before the data window (these sit in the 2016 file).
    early = df[df["year"] == 2016].head(5).copy()
    early["transaction_id"] = _transaction_ids(rng, len(early))
    early["date"] = pd.Timestamp("2015-12-15")
    body = pd.concat([df, dups], ignore_index=True).sort_values(["year", "date"], kind="stable")
    tail = pd.concat([changed, deleted, early], ignore_index=True)
    return pd.concat([body, tail], ignore_index=True).assign(year=lambda x: x["date"].dt.year.where(x["date"].dt.year >= 2016, 2016))


def _write_ppd(rows: pd.DataFrame, raw: Path, years: list[int]) -> None:
    out = raw / "ppd"
    out.mkdir(parents=True, exist_ok=True)
    cols = ["transaction_id", "price", "date", "postcode", "property_type", "new_build", "tenure", "paon", "saon",
            "street", "locality", "town", "district", "county", "category", "status"]
    for year in years:
        part = rows[rows["year"] == year][cols].copy()
        # Superseding versions must come after the original: the generator already placed them in the tail.
        part["date"] = pd.to_datetime(part["date"]).dt.strftime("%Y-%m-%d 00:00")
        part.fillna("").to_csv(out / f"pp-{year}.csv", header=False, index=False, quoting=csv.QUOTE_ALL)


# ---------------------------------------------------------------------------
# Geography files
# ---------------------------------------------------------------------------
def _write_geography(raw: Path, files: dict, pc: pd.DataFrame, lsoa: pd.DataFrame, districts: pd.DataFrame,
                     rng: np.random.Generator) -> None:
    cp_dir = raw / files["codepoint_dir"]
    shutil.rmtree(cp_dir.parent.parent, ignore_errors=True)
    cp_dir.mkdir(parents=True, exist_ok=True)
    live = pc[~pc["terminated"]]
    for area, grp in live.groupby(live["district"].str[:2]):
        cp = pd.DataFrame({"PC": grp["postcode"], "PQ": 10, "EA": grp["easting"].astype(int), "NO": grp["northing"].astype(int),
                           "CY": "E92000001", "RH": "E19000001", "LH": "E18000001", "CC": "E10000001", "DC": grp["lad"],
                           "WC": "E05000001"})
        cp.to_csv(cp_dir / f"{area.lower()}.csv", header=False, index=False, quoting=csv.QUOTE_NONNUMERIC)

    lookup = pc[pc["in_lookup"]].assign(doterm=lambda d: np.where(d["terminated"], "202301", ""), dointr="199001")
    welsh = pd.DataFrame({"postcode": [f"ZW{i} 1AA" for i in range(1, 4)], "lsoa": "W01000001", "lad": "W06000015",
                          "lad_name": "Cardiff", "doterm": "", "dointr": "198001"})
    full = pd.concat([lookup[["postcode", "lsoa", "lad", "lad_name", "doterm", "dointr"]], welsh], ignore_index=True)
    lk = pd.DataFrame({"pcds": full["postcode"], "pcd7": full["postcode"].str.replace(" ", ""),
                       "pcd8": full["postcode"].str.replace(" ", "  "), "dointr": full["dointr"], "doterm": full["doterm"],
                       "usertype": "0", "oa21cd": "E00000001", "lsoa21cd": full["lsoa"], "msoa21cd": "E02000001",
                       "ladcd": full["lad"], "lsoa21nm": "Synthetic LSOA", "msoa21nm": "Synthetic MSOA",
                       "ladnm": full["lad_name"], "ladnmw": ""})
    path = raw / files["lookup_csv"]
    path.parent.mkdir(parents=True, exist_ok=True)
    lk.to_csv(path, index=False, quoting=csv.QUOTE_ALL)

    imd = pd.DataFrame({
        "LSOA code (2021)": lsoa["lsoa"], "LSOA name (2021)": "Synthetic LSOA",
        "Index of Multiple Deprivation (IMD) Score": lsoa["imd_score"].round(3),
        "Index of Multiple Deprivation (IMD) Decile (where 1 is most deprived 10% of LSOAs)": lsoa["imd_decile"],
        "Income Score (rate)": lsoa["imd_income"].round(3), "Employment Score (rate)": lsoa["imd_employment"].round(3),
        "Education, Skills and Training Score": lsoa["imd_education"].round(3),
        "Health Deprivation and Disability Score": lsoa["imd_health"].round(3),
        "Crime Score": lsoa["imd_crime"].round(3),
        "Barriers to Housing and Services Score": lsoa["imd_barriers"].round(3),
        "Living Environment Score": lsoa["imd_living_env"].round(3),
    })
    path = raw / files["imd_csv"]
    path.parent.mkdir(parents=True, exist_ok=True)
    imd.to_csv(path, index=False)


# ---------------------------------------------------------------------------
# Rents (ONS workbooks in their published layouts)
# ---------------------------------------------------------------------------
BEDROOM_RENT = {"2.1": ("Room", 650), "2.2": ("Studio", 850), "2.3": ("One Bedroom", 1150), "2.4": ("Two Bedrooms", 1450),
                "2.5": ("Three Bedrooms", 1750), "2.6": ("Four or more Bedrooms", 2400), "2.7": ("All categories", 1400)}
PIPR_SERIES = ["Index", "Index one bed", "Index two bed", "Index three bed", "Index four or more bed", "Index detached",
               "Index semidetached", "Index terraced", "Index flat maisonette"]
PIPR_PRICE = {"Rental price": 1.0, "Rental price one bed": 0.8, "Rental price two bed": 1.0, "Rental price three bed": 1.2,
              "Rental price four or more bed": 1.6, "Rental price detached": 1.5, "Rental price semidetached": 1.15,
              "Rental price terraced": 1.05, "Rental price flat maisonette": 0.9}


def _write_rents(raw: Path, files: dict, districts: pd.DataFrame, rng: np.random.Generator) -> None:
    lads = districts.drop_duplicates("lad")[["lad", "lad_name"]].reset_index(drop=True)
    factor = np.exp(rng.normal(0, 0.18, len(lads)))
    path = raw / files["prms"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for key, (label, base) in BEDROOM_RENT.items():
            rows = [[None, None, "E92000001", "ENGLAND", 100000, base, base * 0.78, base * 0.97, base * 1.2]]
            for i, r in enumerate(lads.itertuples()):
                mean = base * factor[i]
                rows.append([1000 + i, None, r.lad, r.lad_name, int(rng.integers(300, 3000)), round(mean),
                             round(mean * 0.8), round(mean * 0.97), round(mean * 1.22)])
            sheet = [[None] * 9 for _ in range(5)]
            sheet.append([None, None, None, None, label, None, None, None, None])
            sheet.append([None, "LA Code1", "Area Code1", "Area", "Count of rents", "Mean", "Lower quartile", "Median",
                          "Upper quartile"])
            pd.DataFrame(sheet + rows).to_excel(xw, sheet_name=f"Table{key}", header=False, index=False)

    months = pd.date_range("2015-01-01", "2026-09-01", freq="MS")
    grow = np.exp(0.0035 * (np.arange(len(months)) - months.get_loc(pd.Timestamp("2023-01-01"))))
    recs = []
    for i, r in enumerate(list(lads.itertuples()) + [None]):
        code, name = (r.lad, r.lad_name) if r is not None else ("K02000001", "United Kingdom")
        level = factor[i] if r is not None else 1.0
        for m, g in zip(months, grow, strict=False):
            rec = {"Time period": m, "Area code": code, "Area name": name, "Region or country name": "[z]"}
            for j, s in enumerate(PIPR_SERIES):  # each series drifts slightly differently from the headline index
                rec[s] = 100 * g * (1 + 0.02 * (j % 5 - 2) * (m.year - 2023) / 8)
            for s, mult in PIPR_PRICE.items():
                rec[s] = round(1150 * level * mult * g)
            recs.append(rec)
    table = pd.DataFrame(recs)
    path = raw / files["pipr"]
    path.parent.mkdir(parents=True, exist_ok=True)
    head = pd.DataFrame([["Price Index of Private Rents, UK: monthly price statistics (synthetic)"] + [None] * (table.shape[1] - 1),
                         ["This worksheet contains one table."] + [None] * (table.shape[1] - 1),
                         list(table.columns)])
    body = pd.DataFrame(table.to_numpy(object), columns=range(table.shape[1]))
    head.columns = range(table.shape[1])
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.concat([head, body], ignore_index=True).to_excel(xw, sheet_name="Table 1", header=False, index=False)


# ---------------------------------------------------------------------------
# EPC certificates and the golden pairs
# ---------------------------------------------------------------------------
def _write_epc(raw: Path, files: dict, props: pd.DataFrame, rng: np.random.Generator) -> int:
    have = props[rng.random(len(props)) < 0.78]
    rows, golden = [], []
    for p in have.itertuples():
        for k in range(1 if rng.random() < 0.8 else 2):
            lmk = f"{rng.integers(10**11, 10**12 - 1)}{k}"
            old = k == 1
            rows.append({
                "LMK_KEY": lmk, "ADDRESS": simulate_epc_address(p.saon, p.paon, p.street, rng), "POSTCODE": p.postcode,
                "TOTAL_FLOOR_AREA": round(p.floor_area * (1.04 if old else 1.0), 1), "CURRENT_ENERGY_RATING": p.rating,
                "NUMBER_HABITABLE_ROOMS": p.rooms, "CONSTRUCTION_AGE_BAND": p.age_band,
                "LODGEMENT_DATE": "2014-06-01" if old else f"{int(rng.integers(2016, 2026))}-{int(rng.integers(1, 13)):02d}-15"})
            golden.append({"lmk_key": lmk, "address_key": p.address_key})
    path = raw / Path(files["epc_glob"]).parent / "certificates.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False)
    pd.DataFrame(golden).to_csv(raw / "epc_golden.csv", index=False)
    return len(rows)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def generate_synthetic(cfg: Config) -> dict:
    """Write the synthetic raw files under ``paths.raw`` and return a summary of what was generated."""
    if cfg["mode"] != "synthetic":
        raise ValueError("generate_synthetic only runs with a synthetic config (it would overwrite real raw files).")
    t0 = time.time()
    rng = np.random.default_rng(int(cfg["synthetic"]["seed"]))
    raw, files = cfg.path("raw"), cfg["sources"]["files"]
    raw.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(raw / Path(files["ppd_glob"]).parent, ignore_errors=True)  # no stale years from an earlier run
    shutil.rmtree(cfg.path("interim"), ignore_errors=True)  # caches built from the previous dataset are void

    districts = _build_districts(cfg, rng)
    pc = _build_postcodes(districts, rng)
    lsoa = _build_lsoa(pc, rng)
    props = _build_properties(cfg, pc, lsoa, rng)
    sales = _simulate_sales(cfg, props, rng)
    ppd = _ppd_rows(sales, props, dict(zip(districts["lad"], districts["lad_name"], strict=False)), rng)

    _write_ppd(ppd, raw, [int(y) for y in cfg["sources"]["ppd_years"]])
    _write_geography(raw, files, pc, lsoa, districts, rng)
    _write_rents(raw, files, districts, rng)
    n_epc = _write_epc(raw, files, props, rng)

    summary = {
        "districts": int(len(districts)), "postcodes": int(len(pc)), "terminated_postcodes": int(pc["terminated"].sum()),
        "properties": int(len(props)), "sales": int(len(ppd)), "epc_certificates": n_epc,
        "seconds": round(time.time() - t0, 1),
    }
    log.info("Synthetic dataset written to %s: %s", raw, summary)
    return summary
