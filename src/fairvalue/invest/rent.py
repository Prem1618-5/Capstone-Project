"""Area rent ranges from official ONS statistics.

ONS publishes two complementary rent products:

* PRMS (Private Rental Market Statistics) - lower quartile, median and upper quartile
  monthly rents by local authority and bedroom category. Discontinued; the final
  edition covers Oct 2022 - Sep 2023.
* PIPR (Price Index of Private Rents) - monthly index and *mean* rent by local
  authority, bedroom count and property type, published up to the latest month.

We keep PRMS's quartile *shape* and bring its *level* up to date with PIPR:

    rent_now = rent_PRMS x (PIPR index latest month / mean PIPR index Oct 2022 - Sep 2023)

These are area-level guides, not property-specific rent predictions, and they are
not quality-adjusted (the same 2-bed figure covers a new-build and a tired flat).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from fairvalue.config import Config
from fairvalue.data import sources

PRMS_PERIOD = ("2022-10", "2023-09")
BEDROOM_INDEX = {
    "room": "Index one bed", "studio": "Index one bed", "one_bed": "Index one bed",
    "two_bed": "Index two bed", "three_bed": "Index three bed", "four_plus": "Index four or more bed",
    "all": "Index",
}
TYPE_RENT = {
    "D": "Rental price detached", "S": "Rental price semidetached",
    "T": "Rental price terraced", "F": "Rental price flat maisonette",
}
_LA_CODE = r"^E0[6-9]"  # unitary, metropolitan, non-metropolitan districts and London boroughs


def _pipr_uplift(pipr: pd.DataFrame) -> tuple[pd.DataFrame, pd.Period]:
    """Uplift factor per (lad, index series): latest index / mean index over the PRMS period."""
    latest = pipr["month"].max()
    base_mask = (pipr["month"] >= pd.Period(PRMS_PERIOD[0], "M")) & (pipr["month"] <= pd.Period(PRMS_PERIOD[1], "M"))
    series = sorted(set(BEDROOM_INDEX.values()))
    base = pipr[base_mask].groupby("lad")[series].mean()
    now = pipr[pipr["month"] == latest].set_index("lad")[series]
    uplift = (now / base).dropna(how="all")
    return uplift, latest


def build_rent_tables(cfg: Config) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Return (rent_by_bedroom, rent_by_type, meta). Rents are monthly, in pounds."""
    prms = sources.read_prms(cfg)
    pipr = sources.read_pipr(cfg)
    prms = prms[prms["lad"].str.match(_LA_CODE, na=False)].copy()
    pipr = pipr[pipr["lad"].str.match(_LA_CODE, na=False)].copy()
    uplift, latest = _pipr_uplift(pipr)
    return rent_by_bedroom(prms, uplift), rent_by_type(prms, pipr, latest), {
        "pipr_latest_month": str(latest),
        "prms_period": "Oct 2022 - Sep 2023",
        "note": "Area-level guide, not a property-specific prediction; not quality-adjusted.",
    }


def rent_by_bedroom(prms: pd.DataFrame, uplift: pd.DataFrame) -> pd.DataFrame:
    """PRMS quartiles by bedroom category, uplifted to the latest PIPR month.

    Fallbacks for the uplift: the LA's matching bedroom series -> the LA's overall
    index -> the median uplift across all LAs (logged in `uplift_source`).
    """
    out = prms.copy()
    catchment_median = float(np.nanmedian(uplift["Index"].to_numpy(float)))
    factors, source = [], []
    for lad, bedrooms in zip(out["lad"], out["bedrooms"], strict=False):
        f, src = np.nan, "catchment_median"
        if lad in uplift.index:
            f = uplift.at[lad, BEDROOM_INDEX[bedrooms]]
            src = "la_bedroom"
            if not np.isfinite(f):
                f, src = uplift.at[lad, "Index"], "la_overall"
        if not np.isfinite(f):
            f, src = catchment_median, "catchment_median"
        factors.append(float(f))
        source.append(src)
    out["uplift_factor"] = factors
    out["uplift_source"] = source
    for c in ["mean", "lq", "median", "uq"]:
        out[c] = (out[c] * out["uplift_factor"]).round(0)
    return out[["lad", "area_name", "bedrooms", "count", "lq", "median", "uq", "mean",
                "uplift_factor", "uplift_source"]].reset_index(drop=True)


def rent_by_type(prms: pd.DataFrame, pipr: pd.DataFrame, latest: pd.Period) -> pd.DataFrame:
    """Rent range by property type (D/S/T/F), the unit the scorecard needs.

    Centre = PIPR's latest mean rent for that LA and property type. Spread = the
    LA's PRMS "all categories" quartile-to-mean ratios (catchment median as fallback).
    """
    allcat = prms[prms["bedrooms"] == "all"].set_index("lad")
    ratios = pd.DataFrame({
        "lq": allcat["lq"] / allcat["mean"],
        "median": allcat["median"] / allcat["mean"],
        "uq": allcat["uq"] / allcat["mean"],
    }).replace([np.inf, -np.inf], np.nan)
    fallback = ratios.median()

    now = pipr[pipr["month"] == latest].drop_duplicates("lad").set_index("lad")
    rows = []
    for lad, r in now.iterrows():
        rat = ratios.loc[lad] if lad in ratios.index else None
        use_la = rat is not None and rat.notna().all()
        rat = rat if use_la else fallback
        for ptype, col in TYPE_RENT.items():
            mean = r.get(col, np.nan)
            if not np.isfinite(mean):
                continue
            rows.append({"lad": lad, "area_name": r["area_name"], "property_type": ptype,
                         "lq": round(mean * rat["lq"]), "median": round(mean * rat["median"]),
                         "uq": round(mean * rat["uq"]), "mean": float(mean),
                         "ratio_source": "la_prms" if use_la else "catchment_median"})
    return pd.DataFrame(rows)
