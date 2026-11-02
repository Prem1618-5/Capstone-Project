"""Runtime checks of the data contracts (see docs/architecture.md).

A contract violation raises `ContractError` with every problem found, so a bad input fails loudly at the
boundary between two layers instead of silently degrading a model.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from fairvalue.data.cleaning import CLEAN_SALES_COLUMNS
from fairvalue.data.features import PROPERTY_TYPES, SPLITS


class ContractError(ValueError):
    """A data contract was violated."""


def _raise(name: str, problems: list[str]) -> None:
    if problems:
        raise ContractError(f"{name} contract violated: " + "; ".join(problems))


def check_clean_sales(clean: pd.DataFrame) -> None:
    """Contract 1: one row per kept sale, with the columns in `CLEAN_SALES_COLUMNS`."""
    problems = []
    if list(clean.columns) != CLEAN_SALES_COLUMNS:
        problems.append(f"columns differ from CLEAN_SALES_COLUMNS: {list(clean.columns)}")
    else:
        if not clean["transaction_id"].is_unique:
            problems.append("transaction_id is not unique")
        if not (clean["price"] > 0).all():
            problems.append("non-positive price")
        for col in ["date", "month", "postcode", "lad", "easting", "northing", "dist_km", "address_key"]:
            if clean[col].isna().any():
                problems.append(f"missing values in {col}")
        if not set(clean["property_type"].astype(str).unique()) <= set(PROPERTY_TYPES):
            problems.append("property_type outside D/S/T/F")
        if not (clean["in_history"] | clean["in_eval"]).all():
            problems.append("a row is in neither in_history nor in_eval")
    _raise("clean_sales", problems)


def check_model_features(mf: pd.DataFrame) -> None:
    """Contract 2: features, target, log_index_row and split, with a finite target wherever a split is used."""
    problems = []
    cols = mf.attrs.get("feature_columns")
    required = {"transaction_id", "price", "date", "month", "target", "log_index_row", "split", "in_history",
                "in_eval", "property_type", "lad", "district"}
    if not cols:
        problems.append("mf.attrs['feature_columns'] is missing")
    else:
        absent = sorted(set(cols) - set(mf.columns))
        if absent:
            problems.append(f"feature columns missing: {absent}")
    absent = sorted(required - set(mf.columns))
    if absent:
        problems.append(f"required columns missing: {absent}")
    if not problems:
        bad = sorted(set(mf["split"].unique()) - set(SPLITS))
        if bad:
            problems.append(f"unknown split labels {bad}")
        used = mf["split"] != "none"
        if not np.isfinite(mf.loc[used, "target"].to_numpy(float)).all():
            problems.append("non-finite target in a used split")
        if not mf.loc[mf["split"].isin(["calib", "test"]), "in_eval"].all():
            problems.append("calib/test rows outside the fixed evaluation filter")
        if not mf.loc[mf["split"].isin(["train", "inner_valid"]), "in_history"].all():
            problems.append("train rows outside the configured history")
        numeric = [c for c in cols if c != "property_type"]
        if np.isinf(mf[numeric].to_numpy(float, na_value=np.nan)).any():
            problems.append("infinite feature value")
    _raise("model_features", problems)


def check_area_index(idx: pd.DataFrame) -> None:
    """Contract 3: one row per (lad, property_type, month_id), with the catchment-wide ALL fallback."""
    problems = []
    absent = sorted({"lad", "property_type", "month_id", "month", "log_index", "index", "n_window"} - set(idx.columns))
    if absent:
        problems.append(f"columns missing: {absent}")
    else:
        if idx.duplicated(["lad", "property_type", "month_id"]).any():
            problems.append("duplicate (lad, property_type, month_id)")
        if "ALL" not in set(idx["lad"].astype(str)):
            problems.append("no ALL fallback rows")
        if idx["log_index"].notna().sum() == 0:
            problems.append("index is empty")
    _raise("area_index", problems)
