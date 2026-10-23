"""Investment scorecard: one row per (postcode district, property type).

It joins four independent pieces of evidence:

* price  - the fair-value engine's band for a typical recently sold property there;
* rent   - ONS area rents for that local authority and property type (rent.py);
* growth - historical appreciation and volatility from our own price index;
* place  - English Indices of Deprivation 2025, averaged over the district.

Gross yield is reported as a *range*, because both rent and price are uncertain:

    yield_low  = rent lower quartile x 12 / price upper bound (80%)
    yield_mid  = rent median        x 12 / fair price
    yield_high = rent upper quartile x 12 / price lower bound (80%)

Land value (MHCLG policy-appraisal estimates) is shown as context only and never
enters any score: the publisher restricts it to appraisal use.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from fairvalue.config import Config

LAND_VALUE_URL = ("https://assets.publishing.service.gov.uk/media/69b2d95f912f3f96bf687b1c/"
                  "Land_value_estimates_for_policy_appraisal_2023.xlsx")
LAND_VALUE_FILE = "landvalue/land_value_2023.xlsx"
LAND_VALUE_FIXED_NOTE = "Land value: context only, not used in scoring (MHCLG policy-appraisal estimates)"

AREA_PRICE_COLUMNS = ["district", "lad", "lad_name", "property_type", "n_sales_12m",
                      "price_mid", "lo80", "hi80", "lo90", "hi90"]
SCORECARD_COLUMNS = [
    *AREA_PRICE_COLUMNS,
    "rent_lq", "rent_median", "rent_uq", "yield_low", "yield_mid", "yield_high",
    "appreciation", "volatility", "growth_1y",
    "imd_score", "imd_decile", "imd_crime", "imd_living_env", "neighbourhood_score",
    "lat", "lon", "dist_km", "land_value_note",
]


def _mode(s: pd.Series):
    m = s.dropna().mode()
    return m.iloc[0] if len(m) else None


def district_neighbourhood(geo: pd.DataFrame, radius_km: float) -> pd.DataFrame:
    """Average location and deprivation per postcode district inside the radius.

    Live postcodes are preferred: terminated ones only have fallback (centroid)
    coordinates and would blur the district centre.
    """
    g = geo[geo["dist_km"] <= radius_km].copy()
    live = ~g["terminated"].astype("boolean").fillna(False).to_numpy(bool)
    has_live = pd.Series(live, index=g.index).groupby(g["district"]).transform("any").to_numpy(bool)
    g = g[live | ~has_live]
    agg = g.groupby("district").agg(
        lad=("lad", _mode), lad_name=("lad_name", _mode),
        lat=("lat", "mean"), lon=("lon", "mean"), dist_km=("dist_km", "mean"),
        imd_score=("imd_score", "mean"), imd_decile=("imd_decile", "mean"),
        imd_crime=("imd_crime", "mean"), imd_living_env=("imd_living_env", "mean"),
        n_postcodes=("postcode", "size"),
    )
    return agg.reset_index()


def read_land_value(cfg: Config) -> pd.DataFrame | None:
    """MHCLG residential land value (2023, medium site density, median £/ha) by LA, if downloaded."""
    path = Path(cfg.path("raw")) / LAND_VALUE_FILE
    if not path.exists():
        return None
    raw = pd.read_excel(path, sheet_name="Residential", header=None)
    cells = [[str(v) for v in raw.iloc[i].tolist()] for i in range(min(15, len(raw)))]
    head = next(i for i, row in enumerate(cells) if "LA Code" in row)
    medium = next(j for j, v in enumerate(cells[head - 1]) if v.startswith("Medium site density"))
    col = next(j for j in range(medium, raw.shape[1]) if "Median" in cells[head][j])
    code_col = cells[head].index("LA Code")
    body = raw.iloc[head + 1:, [code_col, col]].copy()
    body.columns = ["lad", "land_value_per_ha"]
    body["land_value_per_ha"] = pd.to_numeric(body["land_value_per_ha"], errors="coerce")
    return body.dropna().astype({"lad": "string"})


def build_scorecard(area_prices: pd.DataFrame, growth: pd.DataFrame, rent_by_type: pd.DataFrame,
                    neighbourhood: pd.DataFrame, land_value: pd.DataFrame | None = None) -> pd.DataFrame:
    """Join price, rent, growth and neighbourhood evidence into one row per (district, type)."""
    sc = area_prices[AREA_PRICE_COLUMNS].copy()
    sc["property_type"] = sc["property_type"].astype(str)
    sc["lad"] = sc["lad"].astype(str)

    rents = rent_by_type.rename(columns={"lq": "rent_lq", "median": "rent_median", "uq": "rent_uq"})
    rents = rents.assign(lad=rents["lad"].astype(str), property_type=rents["property_type"].astype(str))
    sc = sc.merge(rents[["lad", "property_type", "rent_lq", "rent_median", "rent_uq"]],
                  on=["lad", "property_type"], how="left")

    gr = growth.assign(lad=growth["lad"].astype(str), property_type=growth["property_type"].astype(str))
    sc = sc.merge(gr[["lad", "property_type", "appreciation", "volatility", "growth_1y"]],
                  on=["lad", "property_type"], how="left")

    nb = neighbourhood.copy()
    # Higher = less deprived; percentile across every catchment district.
    nb["neighbourhood_score"] = (-nb["imd_score"]).rank(pct=True)
    sc = sc.merge(nb[["district", "imd_score", "imd_decile", "imd_crime", "imd_living_env",
                      "neighbourhood_score", "lat", "lon", "dist_km"]], on="district", how="left")

    with np.errstate(divide="ignore", invalid="ignore"):
        sc["yield_low"] = sc["rent_lq"] * 12 / sc["hi80"]
        sc["yield_mid"] = sc["rent_median"] * 12 / sc["price_mid"]
        sc["yield_high"] = sc["rent_uq"] * 12 / sc["lo80"]

    sc["land_value_note"] = LAND_VALUE_FIXED_NOTE
    if land_value is not None and len(land_value):
        lv = sc["lad"].map(land_value.set_index("lad")["land_value_per_ha"].to_dict())
        has = lv.notna()
        sc.loc[has, "land_value_note"] = [
            f"Residential land ~£{v / 1e6:,.1f}m per hectare (MHCLG 2023 policy-appraisal estimate, "
            "medium density, median) - context only, not used in scoring" for v in lv[has]]
    return sc[SCORECARD_COLUMNS].reset_index(drop=True)
