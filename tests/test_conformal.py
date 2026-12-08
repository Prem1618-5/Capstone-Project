"""Split / Mondrian conformal intervals (rung D)."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from fairvalue.models.conformal import ConformalCalibrator, conformal_quantile


def test_quantile_definition():
    scores = np.arange(1, 11, dtype=float)  # n = 10
    for level in (0.5, 0.8, 0.9):
        k = math.ceil((10 + 1) * level)
        assert conformal_quantile(scores, level) == scores[min(k, 10) - 1]
    assert conformal_quantile(np.array([]), 0.9) != conformal_quantile(np.array([]), 0.9)  # NaN
    assert conformal_quantile(np.array([3.0, np.nan, 1.0]), 0.5) == 3.0  # NaNs ignored, n=2 -> k=2


def _frame(n, rng, scale_by_type):
    t = rng.choice(list(scale_by_type), n)
    sd = np.array([scale_by_type[x] for x in t])
    return pd.DataFrame({"property_type": t, "target": rng.normal(0, sd)}), np.zeros(n)


@pytest.mark.parametrize("method", ["global", "mondrian"])
def test_coverage_on_exchangeable_data(method):
    rng = np.random.default_rng(0)
    calib, yhat = _frame(4000, rng, {"D": 0.1, "F": 0.1})
    test, yhat_t = _frame(20000, rng, {"D": 0.1, "F": 0.1})
    cal = ConformalCalibrator([0.8, 0.9], method=method).fit(calib, yhat)
    for lv in (0.8, 0.9):
        q = cal.half_width(test, lv)
        cover = np.mean(np.abs(test["target"].to_numpy() - yhat_t) <= q)
        assert abs(cover - lv) < 0.03


def test_mondrian_gives_each_group_its_own_width():
    rng = np.random.default_rng(1)
    calib, yhat = _frame(6000, rng, {"D": 0.05, "F": 0.25})
    test, yhat_t = _frame(20000, rng, {"D": 0.05, "F": 0.25})
    cal = ConformalCalibrator([0.9], method="mondrian").fit(calib, yhat)
    q = cal.group_q[0.9]
    assert q[("F",)] > 3 * q[("D",)]
    # Per-group coverage holds, which a single global width would not achieve.
    hw = cal.half_width(test, 0.9)
    for t in ("D", "F"):
        m = (test["property_type"] == t).to_numpy()
        assert abs(np.mean(np.abs(test["target"].to_numpy()[m]) <= hw[m]) - 0.9) < 0.03
    glob = ConformalCalibrator([0.9], method="global").fit(calib, yhat)
    m = (test["property_type"] == "F").to_numpy()
    assert np.mean(np.abs(test["target"].to_numpy()[m]) <= glob.half_width(test, 0.9)[m]) < 0.85


def test_small_groups_fall_back_to_global():
    rng = np.random.default_rng(2)
    calib, yhat = _frame(1000, rng, {"D": 0.1})
    calib.loc[:9, "property_type"] = "S"  # only 10 rows -> below min_group
    cal = ConformalCalibrator([0.9], method="mondrian", min_group=200).fit(calib, yhat)
    assert ("S",) not in cal.group_q[0.9]
    hw = cal.half_width(pd.DataFrame({"property_type": ["S", "T"]}), 0.9)
    assert np.allclose(hw, cal.global_q[0.9])


def test_round_trip():
    rng = np.random.default_rng(3)
    calib, yhat = _frame(3000, rng, {"D": 0.1, "F": 0.2})
    cal = ConformalCalibrator([0.8, 0.9], method="mondrian").fit(calib, yhat)
    back = ConformalCalibrator.from_dict(cal.to_dict())
    test, _ = _frame(100, rng, {"D": 0.1, "F": 0.2})
    for lv in (0.8, 0.9):
        assert np.allclose(back.half_width(test, lv), cal.half_width(test, lv))


def test_normalized_conformal_adapts_and_round_trips():
    rng = np.random.default_rng(4)
    n_cal, n_test = 3000, 6000
    def make_df(n):
        d = rng.uniform(0, 40, n)
        pt = rng.choice(["D", "S", "T", "F"], n)
        sd = np.where(d < 10, 0.25, 0.08)
        return pd.DataFrame({
            "property_type": pt, "has_prev": rng.integers(0, 2, n),
            "dist_km": d, "log_index_row": np.full(n, 13.0),
            "target": rng.normal(0, sd),
        })
    cal_df, test_df = make_df(n_cal), make_df(n_test)
    cal = ConformalCalibrator([0.8, 0.9], method="normalized", group_by=["property_type", "has_prev"]).fit(
        cal_df, np.zeros(n_cal)
    )
    hw_inner = cal.half_width(test_df[test_df["dist_km"] < 10], 0.8, yhat=np.zeros((test_df["dist_km"] < 10).sum()))
    hw_outer = cal.half_width(test_df[test_df["dist_km"] >= 10], 0.8, yhat=np.zeros((test_df["dist_km"] >= 10).sum()))
    assert hw_inner.mean() > 1.5 * hw_outer.mean()
    hw_all = cal.half_width(test_df, 0.8, yhat=np.zeros(n_test))
    cov = np.mean(np.abs(test_df["target"].to_numpy()) <= hw_all)
    assert abs(cov - 0.8) < 0.03
    back = ConformalCalibrator.from_dict(cal.to_dict())
    assert np.allclose(back.half_width(test_df, 0.8, yhat=np.zeros(n_test)), hw_all)
