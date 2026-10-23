"""Accuracy and uncertainty metrics (proposal section 7.4)."""

from __future__ import annotations

import numpy as np
import pandas as pd


def price_metrics(y: np.ndarray, pred: pd.DataFrame) -> dict:
    """y: actual prices; pred: frame with pred, lo80, hi80, lo90, hi90."""
    y = np.asarray(y, float)
    p = pred["pred"].to_numpy(float)
    ape = np.abs(p - y) / y
    out = {
        "n": int(len(y)),
        "mdape": float(np.median(ape)),
        "within_10": float(np.mean(ape <= 0.10)),
        "within_20": float(np.mean(ape <= 0.20)),
        "mape": float(np.mean(ape)),
        "median_log_error": float(np.median(np.log(p / y))),  # bias: >0 means over-prediction
    }
    for tag in (80, 90):
        if f"lo{tag}" in pred:
            lo, hi = pred[f"lo{tag}"].to_numpy(float), pred[f"hi{tag}"].to_numpy(float)
            out[f"coverage_{tag}"] = float(np.mean((y >= lo) & (y <= hi)))
            out[f"width_{tag}"] = float(np.median((hi - lo) / p))  # median relative width
    return out


PRICE_BANDS = [0, 250_000, 500_000, 1_000_000, 2_000_000, np.inf]
PRICE_BAND_LABELS = ["<£250k", "£250k-500k", "£500k-1m", "£1m-2m", ">£2m"]
DIST_BANDS = [0, 10, 20, 35, 50.01]
DIST_LABELS = ["0-10 km", "10-20 km", "20-35 km", "35-50 km"]


def segment_columns(df: pd.DataFrame) -> pd.DataFrame:
    seg = pd.DataFrame(index=df.index)
    seg["property_type"] = df["property_type"].astype(str).map(
        {"D": "Detached", "S": "Semi-detached", "T": "Terraced", "F": "Flat/maisonette"})
    seg["price_band"] = pd.cut(df["price"], PRICE_BANDS, labels=PRICE_BAND_LABELS, right=False).astype(str)
    seg["distance_band"] = pd.cut(df["dist_km"], DIST_BANDS, labels=DIST_LABELS, right=False).astype(str)
    seg["new_build"] = np.where(df["is_new_build"] == 1, "New build", "Existing")
    seg["tenure"] = np.where(df["is_leasehold"] == 1, "Leasehold", "Freehold")
    seg["repeat_sale"] = np.where(df.get("has_prev", 0) == 1, "Sold before", "First sale in data")
    seg["borough"] = df["lad_name"].astype(str)
    return seg


def segment_table(df: pd.DataFrame, pred: pd.DataFrame, by: str, min_n: int = 30) -> pd.DataFrame:
    seg = segment_columns(df)
    rows = []
    for key, idx in seg.groupby(by).groups.items():
        if len(idx) < min_n:
            continue
        m = price_metrics(df.loc[idx, "price"], pred.loc[idx])
        rows.append({by: key, **m})
    if not rows:
        return pd.DataFrame(columns=[by, "n"])
    return pd.DataFrame(rows).sort_values("n", ascending=False).reset_index(drop=True)
