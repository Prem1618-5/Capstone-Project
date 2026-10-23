"""The local price index tracks market movement and degrades gracefully."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from fairvalue.models.price_index import ALL, build_area_index, growth_stats, lookup_log_index, month_id


@pytest.fixture(scope="module")
def trend_sales():
    """Two LADs, two types, prices rising 1% a month plus noise."""
    rng = np.random.default_rng(1)
    months = pd.period_range("2018-01", "2021-12", freq="M")
    rows = []
    for k, m in enumerate(months):
        for lad, lvl in [("E09000001", 13.0), ("E07000001", 12.5)]:
            for t, prem in [("D", 0.4), ("F", -0.2)]:
                for _ in range(40):
                    rows.append((lad, t, m, np.exp(lvl + prem + 0.01 * k + rng.normal(0, 0.1))))
    return pd.DataFrame(rows, columns=["lad", "property_type", "month", "price"])


def test_index_recovers_trend(cfg, trend_sales):
    idx = build_area_index(cfg, trend_sales)
    for (lad, t), g in idx[idx["lad"] != ALL].groupby(["lad", "property_type"]):
        g = g.dropna(subset=["log_index"])
        slope = np.polyfit(g["month_id"], g["log_index"], 1)[0]
        assert 0.008 < slope < 0.012, (lad, t, slope)  # true slope 0.01 per month
        assert np.corrcoef(g["month_id"], g["log_index"])[0, 1] > 0.98
    # The index level separates the two types (it carries the type premium).
    last = idx[(idx["lad"] == "E09000001")].groupby("property_type")["log_index"].last()
    assert last["D"] - last["F"] == pytest.approx(0.6, abs=0.1)


def test_unknown_lad_falls_back_to_all(cfg, trend_sales):
    idx = build_area_index(cfg, trend_sales)
    rows = pd.DataFrame({"lad": ["E09999999"], "property_type": ["D"], "month": [pd.Period("2020-06", "M")]})
    got = lookup_log_index(idx, rows)[0]
    want = idx[(idx["lad"] == ALL) & (idx["property_type"] == "D") & (idx["month"] == pd.Period("2020-06", "M"))]
    assert got == pytest.approx(float(want["log_index"].iloc[0]))


def test_future_months_are_clamped_and_freeze_caps(cfg, trend_sales):
    idx = build_area_index(cfg, trend_sales)
    last_id = int(idx["month_id"].max())
    far = pd.DataFrame({"lad": ["E09000001"] * 2, "property_type": ["F"] * 2,
                        "month": [pd.Period("2030-01", "M"), pd.Period("2035-07", "M")]})
    vals = lookup_log_index(idx, far)
    ref = idx[(idx["lad"] == "E09000001") & (idx["property_type"] == "F") & (idx["month_id"] == last_id)]
    assert np.allclose(vals, float(ref["log_index"].iloc[0]))

    freeze = int(month_id(pd.Series([pd.Period("2020-01", "M")]))[0])
    later = pd.DataFrame({"lad": ["E09000001"], "property_type": ["F"], "month": [pd.Period("2021-06", "M")]})
    frozen = lookup_log_index(idx, later, freeze_month_id=freeze)[0]
    at_freeze = idx[(idx["lad"] == "E09000001") & (idx["property_type"] == "F") & (idx["month_id"] == freeze)]
    assert frozen == pytest.approx(float(at_freeze["log_index"].iloc[0]))


def test_growth_stats(cfg, trend_sales):
    idx = build_area_index(cfg, trend_sales)
    g = growth_stats(idx, years=2)
    row = g[(g["lad"] == "E09000001") & (g["property_type"] == "D")].iloc[0]
    assert row["appreciation"] == pytest.approx(np.expm1(0.12), abs=0.03)  # 1%/month ~ 12.7%/year
    assert row["volatility"] < 0.05


def test_index_on_synthetic_catchment(cfg, cleaned):
    hist = cleaned[0][cleaned[0]["in_history"]]
    idx = build_area_index(cfg, hist)
    assert idx["log_index"].notna().mean() > 0.9
    assert set(idx["lad"]) >= set(hist["lad"].astype(str)) | {ALL}
