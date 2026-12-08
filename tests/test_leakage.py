"""Leakage controls (proposal section 7.2): no future data may reach a past prediction.

Method: corrupt prices from month M onwards and rebuild. Anything that is
legitimately "as of" month m (which sees sales up to m - lag - 1) must be
bit-for-bit identical for m <= M + lag. Each test also checks that later months
*do* change, so the test has the power to catch a leak.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fairvalue.data.cleaning import mad_outliers
from fairvalue.data.features import build_model_features
from fairvalue.models.price_index import build_area_index, month_id

CUT = pd.Period("2021-06", freq="M")


def _corrupt(df: pd.DataFrame, cut: pd.Period, factor: float = 3.0) -> pd.DataFrame:
    out = df.copy()
    late = out["month"] >= cut
    out.loc[late, "price"] = out.loc[late, "price"] * factor
    return out


@pytest.fixture(scope="module")
def lag(cfg):
    return int(cfg["features"]["as_of_lag_months"])


def test_price_index_is_past_only(cfg, cleaned, lag):
    hist = cleaned[0][cleaned[0]["in_history"]]
    a = build_area_index(cfg, hist).set_index(["lad", "property_type", "month_id"])["log_index"]
    b = build_area_index(cfg, _corrupt(hist, CUT)).set_index(["lad", "property_type", "month_id"])["log_index"]
    b = b.reindex(a.index)
    safe = a.index.get_level_values("month_id") <= month_id(pd.Series([CUT]))[0] + lag
    np.testing.assert_array_equal(a[safe].to_numpy(), b[safe].to_numpy())
    # Power check: after the cut the corrupted index is clearly higher.
    late = ~safe & a.notna().to_numpy()
    assert (b[late] - a[late]).mean() > 0.5


def test_features_are_past_only(cfg, ring, cleaned, lag):
    clean = cleaned[0]
    geo = ring[1]
    mf_a, _ = build_model_features(cfg, clean, geo)
    mf_b, _ = build_model_features(cfg, _corrupt(clean, CUT), geo)
    a = mf_a.set_index("transaction_id")
    b = mf_b.set_index("transaction_id").reindex(a.index)
    safe = (a["month"] <= CUT + lag).to_numpy()
    cols = ["postcode_level", "postcode_n", "sector_level", "sector_n", "district_level", "district_n",
            "postcode_type_level", "postcode_type_n", "sector_type_level", "sector_type_n",
            "sector_momentum", "log_index", "prev_value", "years_since_prev", "has_prev",
            "n_prev_sales", "index_change_since_prev"]
    cols += [c for c in ("street_level", "street_n") if c in a.columns]
    # atol 1e-9: the vectorised cumulative sum runs across all keys, so corrupted rows of
    # *other* keys can change the last float bits (~1e-14) without carrying information.
    for c in cols:
        np.testing.assert_allclose(a.loc[safe, c].to_numpy(float), b.loc[safe, c].to_numpy(float),
                                   rtol=0, atol=1e-9, equal_nan=True, err_msg=c)
    # Power check: area levels of later rows do respond to the corrupted history.
    late = ~safe & (a["month"] >= CUT + lag + 4).to_numpy()
    assert not np.allclose(a.loc[late, "log_index"], b.loc[late, "log_index"])


def test_previous_sale_respects_registration_lag(cfg, model_features, lag):
    mf, _ = model_features
    rows = mf[mf["has_prev"] == 1]
    assert len(rows) > 0
    # years_since_prev >= (lag + 1) months minus partial-month slack
    assert rows["years_since_prev"].min() > lag / 12.0 - 1 / 12.0


def test_mad_outlier_scale_uses_pre_calibration_data_only(cfg, cleaned):
    """Add heavy noise to every price on/after calib_start.

    If the robust scale (median/MAD of residuals) were estimated on all rows, the
    noise would inflate it and change which *pre-calibration* rows are flagged.
    The index is past-only, so pre-calibration residuals cannot change either.
    """
    hist = cleaned[0][cleaned[0]["in_history"]].copy()
    calib = pd.Timestamp(cfg["split"]["calib_start"])
    noisy = hist.assign(price=hist["price"].astype(float))
    late = noisy["date"] >= calib
    rng = np.random.default_rng(0)
    noisy.loc[late, "price"] = noisy.loc[late, "price"] * np.exp(rng.normal(0, 0.8, late.sum()))
    fa = mad_outliers(cfg, hist)
    fb = mad_outliers(cfg, noisy)
    pre = (hist["date"] < calib).to_numpy()
    assert (fa[pre].to_numpy() == fb[pre].to_numpy()).all()
    assert fb[~pre].sum() > fa[~pre].sum()  # power: the noise is detected after calibration
