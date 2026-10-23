"""Tests for rent, scorecard and optimizer (contract 5)."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from fairvalue.config import load_config
from fairvalue.invest.optimizer import optimize, pareto_mask, solve_portfolio
from fairvalue.invest.scorecard import SCORECARD_COLUMNS, build_scorecard, district_neighbourhood


def _area_prices() -> pd.DataFrame:
    return pd.DataFrame({
        "district": ["A1", "A1", "B2", "C3"],
        "lad": ["L1", "L1", "L2", "L2"],
        "lad_name": ["One", "One", "Two", "Two"],
        "property_type": ["F", "T", "F", "S"],
        "n_sales_12m": [100, 50, 80, 40],
        "price_mid": [300_000.0, 400_000.0, 250_000.0, 500_000.0],
        "lo80": [240_000.0, 340_000.0, 200_000.0, 420_000.0],
        "hi80": [360_000.0, 460_000.0, 300_000.0, 580_000.0],
        "lo90": [220_000.0, 320_000.0, 180_000.0, 400_000.0],
        "hi90": [380_000.0, 480_000.0, 320_000.0, 600_000.0],
    })


def _scorecard() -> pd.DataFrame:
    growth = pd.DataFrame({"lad": ["L1", "L1", "L2", "L2"], "property_type": ["F", "T", "F", "S"],
                           "appreciation": [0.02, 0.04, 0.01, 0.03], "volatility": [0.05, 0.08, 0.03, 0.06],
                           "growth_1y": [0.01, 0.02, 0.0, 0.01]})
    rents = pd.DataFrame({"lad": ["L1", "L1", "L2", "L2"], "property_type": ["F", "T", "F", "S"],
                          "lq": [1000, 1300, 900, 1500], "median": [1200, 1500, 1000, 1800],
                          "uq": [1500, 1800, 1200, 2100]})
    nb = pd.DataFrame({"district": ["A1", "B2", "C3"], "imd_score": [10.0, 30.0, 20.0],
                       "imd_decile": [8.0, 3.0, 5.0], "imd_crime": [0.0, 1.0, 0.5],
                       "imd_living_env": [10.0, 30.0, 20.0], "lat": [51.5, 51.4, 51.3],
                       "lon": [-0.1, -0.2, -0.3], "dist_km": [5.0, 15.0, 40.0]})
    return build_scorecard(_area_prices(), growth, rents, nb)


def test_scorecard_yields_and_columns():
    sc = _scorecard()
    assert list(sc.columns) == SCORECARD_COLUMNS
    r = sc[(sc["district"] == "A1") & (sc["property_type"] == "F")].iloc[0]
    assert r["yield_mid"] == pytest.approx(1200 * 12 / 300_000)
    assert r["yield_low"] == pytest.approx(1000 * 12 / 360_000)
    assert r["yield_high"] == pytest.approx(1500 * 12 / 240_000)
    assert r["yield_low"] < r["yield_mid"] < r["yield_high"]
    # Least deprived district gets the highest neighbourhood score
    assert sc.loc[sc["district"] == "A1", "neighbourhood_score"].iloc[0] == 1.0


def test_budget_conservative_vs_point():
    sc = _scorecard()
    req = {"budget": 330_000, "min_sales": 0}
    cons = optimize(sc, {**req, "conservative": True})
    loose = optimize(sc, {**req, "conservative": False})
    assert all(o["hi80"] <= 330_000 for o in cons["options"])
    assert all(o["price_mid"] <= 330_000 for o in loose["options"])
    assert loose["n_feasible"] > cons["n_feasible"]


def test_weights_change_ranking():
    sc = _scorecard()
    base = {"budget": 1e7, "min_sales": 0}
    by_growth = optimize(sc, {**base, "weights": {"appreciation": 1, "yield": 0, "neighbourhood": 0, "stability": 0}})
    by_yield = optimize(sc, {**base, "weights": {"appreciation": 0, "yield": 1, "neighbourhood": 0, "stability": 0}})
    assert by_growth["options"][0]["district"] == "A1" and by_growth["options"][0]["property_type"] == "T"
    top_yield = by_yield["options"][0]
    assert top_yield["yield_mid"] == max(o["yield_mid"] for o in by_yield["options"])
    assert by_growth["options"][0] != top_yield
    assert sum(by_yield["weights"].values()) == pytest.approx(1.0)


def test_scores_do_not_depend_on_budget():
    sc = _scorecard()
    hi = {o["district"] + o["property_type"]: o["total_score"] for o in optimize(sc, {"budget": 1e7, "min_sales": 0})["options"]}
    lo = {o["district"] + o["property_type"]: o["total_score"] for o in optimize(sc, {"budget": 400_000, "min_sales": 0})["options"]}
    for k, v in lo.items():
        assert hi[k] == pytest.approx(v)


def test_filters_distance_decile_and_sales():
    sc = _scorecard()
    res = optimize(sc, {"budget": 1e7, "max_distance_km": 20, "min_imd_decile": 4, "min_sales": 60})
    assert {(o["district"], o["property_type"]) for o in res["options"]} == {("A1", "F")}


def test_pareto_mask_small_example():
    s = np.array([[0.9, 0.9], [0.5, 0.5], [1.0, 0.1], [0.9, 0.9]])
    # row 1 is dominated by row 0; rows 0 and 3 are equal so neither dominates the other
    assert pareto_mask(s).tolist() == [True, False, True, True]


def test_portfolio_ilp_respects_constraints():
    cand = pd.DataFrame({
        "district": ["A", "B", "C", "D", "E"], "lad": ["L1", "L1", "L2", "L3", "L3"],
        "price_mid": [300.0, 250.0, 400.0, 200.0, 150.0], "total_score": [0.9, 0.8, 0.7, 0.6, 0.5],
    })
    sol = solve_portfolio(cand, total_budget=700.0, size=3, max_per_lad=1)
    chosen = cand.loc[sol["options"]]
    assert sol["status"] == "optimal"
    assert chosen["price_mid"].sum() <= 700.0
    assert len(chosen) <= 3
    assert chosen["lad"].value_counts().max() <= 1
    # Best: A (L1, 300) + C (L2, 400) = exactly 700 -> 1.6; adding any L3 option would bust the budget.
    assert sol["total_score"] == pytest.approx(0.9 + 0.7)
    assert set(chosen["district"]) == {"A", "C"}


def test_optimize_portfolio_and_json():
    sc = _scorecard()
    res = optimize(sc, {"budget": 1e7, "min_sales": 0, "portfolio_budget": 800_000, "portfolio_size": 2,
                        "max_per_lad": 1})
    json.dumps(res)  # must be serialisable
    p = res["portfolio"]
    assert p["total_price"] <= 800_000
    assert len({o["lad"] for o in p["options"]}) == len(p["options"])
    assert res["check_before_you_decide"] and res["caveats"]
    for o in res["options"]:
        assert 0 <= o["robustness"] <= 1
        assert o["total_score"] == pytest.approx(sum(o["contributions"].values()))


def test_district_neighbourhood_prefers_live_postcodes():
    geo = pd.DataFrame({
        "postcode": ["A1 1AA", "A1 1AB", "A1 1AC", "B2 1AA"], "district": ["A1", "A1", "A1", "B2"],
        "lad": ["L1", "L1", "L1", "L2"], "lad_name": ["One", "One", "One", "Two"],
        "terminated": [False, False, True, True], "lat": [51.0, 51.2, 60.0, 50.0], "lon": [0.0] * 4,
        "dist_km": [1.0, 2.0, 3.0, 99.0], "imd_score": [10.0, 20.0, 90.0, 5.0], "imd_decile": [5.0] * 4,
        "imd_crime": [0.0] * 4, "imd_living_env": [0.0] * 4,
    })
    nb = district_neighbourhood(geo, radius_km=50)
    assert nb["district"].tolist() == ["A1"]  # B2 is outside the radius
    assert nb["imd_score"].iloc[0] == pytest.approx(15.0)  # terminated postcode ignored
    assert nb["n_postcodes"].iloc[0] == 2


def test_rent_tables_on_real_files():
    cfg = load_config("base")
    if not (cfg.raw_file("prms").exists() and cfg.raw_file("pipr").exists()):
        pytest.skip("real ONS rent files not downloaded")
    from fairvalue.invest.rent import build_rent_tables

    by_bed, by_type, meta = build_rent_tables(cfg)
    w2 = by_bed[(by_bed["lad"] == "E09000033") & (by_bed["bedrooms"] == "two_bed")].iloc[0]
    assert 2000 < w2["median"] < 6000  # Westminster 2-bed, monthly
    assert w2["lq"] <= w2["median"] <= w2["uq"]
    assert 0.8 < w2["uplift_factor"] < 1.6
    wf = by_type[(by_type["lad"] == "E09000033") & (by_type["property_type"] == "F")].iloc[0]
    assert wf["lq"] < wf["median"] < wf["uq"]
    assert meta["pipr_latest_month"] >= "2026-01"
