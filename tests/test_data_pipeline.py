"""Phase 1-2 exit checks: provenance balances, catchment filters hold, the
evaluation set is fixed across ablations, and feature/split contracts hold."""

from __future__ import annotations

import numpy as np
import pandas as pd

from fairvalue.data import sources
from fairvalue.data.cleaning import CLEAN_SALES_COLUMNS, clean_sales
from fairvalue.data.epc_match import attach_epc
from fairvalue.data.features import EPC_FEATURES, build_model_features, feature_columns


def test_generator_summary(cfg):
    s = cfg.summary
    assert s["sales"] > 10_000
    assert s["terminated_postcodes"] > 0
    assert s["seconds"] < 20


def test_provenance_balances(cleaned):
    clean, prov = cleaned
    assert prov.rows_in == prov.rows_out + prov.dropped_total()
    assert prov.rows_out == int(clean["in_history"].sum())
    reasons = {d.reason for d in prov.drops}
    # The defects planted by the generator are all caught and logged.
    for r in ["missing_postcode", "superseded_record_version", "duplicate_sale", "property_type_other",
              "price_outside_hard_limits", "ppd_category_not_selected", "outside_training_ring"]:
        assert r in reasons
    assert {d.reason: d.rows for d in prov.drops}["duplicate_sale"] > 0
    assert {d.reason: d.rows for d in prov.drops}["outside_load_ring_or_non_england_postcode"] > 0


def test_clean_sales_contract(cleaned):
    clean, _ = cleaned
    assert list(clean.columns) == CLEAN_SALES_COLUMNS
    assert clean["transaction_id"].is_unique
    assert (clean["in_history"] | clean["in_eval"]).all()


def test_catchment_filters(cfg, cleaned):
    clean, _ = cleaned
    assert clean.loc[clean["in_history"], "dist_km"].max() <= cfg["catchment"]["train_ring_km"]
    assert clean.loc[clean["in_eval"], "dist_km"].max() <= cfg["catchment"]["radius_km"]
    assert (clean.loc[clean["in_eval"], "ppd_category"] == "A").all()


def test_eval_set_is_fixed_across_ablations(cfg, ring, cleaned):
    """Ablations may change training data, never the rows we score on."""
    sales, geo, prov = ring
    base_eval = set(cleaned[0].loc[cleaned[0]["in_eval"], "transaction_id"])
    for overrides in [{"cleaning.outlier_rule": "none"}, {"cleaning.outlier_rule": "hard"},
                      {"cleaning.categories": ["A", "B"]}, {"catchment.train_ring_km": 70}]:
        alt, alt_prov = clean_sales(cfg.with_overrides(overrides), sales, geo, prov)
        assert set(alt.loc[alt["in_eval"], "transaction_id"]) == base_eval, overrides
        assert alt_prov.rows_in == alt_prov.rows_out + alt_prov.dropped_total()
    with_b, _ = clean_sales(cfg.with_overrides({"cleaning.categories": ["A", "B"]}), sales, geo, prov)
    assert (with_b.loc[with_b["in_history"], "ppd_category"] == "B").any()


def test_terminated_postcodes_use_sector_centroid(ring):
    _, geo, _ = ring
    term = geo[geo["terminated"].fillna(False).astype(bool)]
    assert len(term) > 0
    assert (term["coord_source"] != "codepoint").all()
    assert term["coord_source"].isin(["sector_centroid", "district_centroid"]).all()
    assert geo["easting"].notna().all()


def test_far_district_dropped_at_load(cfg, ring):
    _, geo, _ = ring
    assert geo["dist_km"].max() <= cfg["catchment"]["load_ring_km"]


def test_model_features_contract(cfg, model_features):
    mf, idx = model_features
    cols = mf.attrs["feature_columns"]
    assert cols == feature_columns(cfg, epc_available=False)
    assert set(cols) <= set(mf.columns)
    assert {"target", "log_index_row", "split", "price", "date"} <= set(mf.columns)
    used = mf[mf["split"] != "none"]
    assert np.isfinite(used["target"]).all()
    # Time-ordered, non-overlapping splits
    order = ["train", "inner_valid", "calib", "test"]
    rng = mf[mf["split"].isin(order)].groupby("split")["date"].agg(["min", "max"]).loc[order]
    for a, b in zip(order, order[1:], strict=False):
        assert rng.loc[a, "max"] < rng.loc[b, "min"], (a, b)
    s = cfg["split"]
    assert rng.loc["calib", "min"] >= pd.Timestamp(s["calib_start"])
    assert rng.loc["test", "min"] >= pd.Timestamp(s["test_start"])
    assert rng.loc["test", "max"] <= pd.Timestamp(s["test_end"])
    # Calibration and test rows come only from the fixed evaluation filter.
    assert mf.loc[mf["split"].isin(["calib", "test"]), "in_eval"].all()
    assert mf.loc[mf["split"].isin(["train", "inner_valid"]), "in_history"].all()


def test_train_window_ablation(cfg, ring, cleaned):
    mf, _ = build_model_features(cfg.with_overrides({"split.train_years": 3}), cleaned[0], ring[1])
    start = pd.Timestamp(cfg["split"]["calib_start"]) - pd.DateOffset(years=3)
    assert mf.loc[mf["split"] == "train", "date"].min() >= start


def test_epc_features_plug_in(cfg, ring, cleaned):
    clean, _ = cleaned
    epc = sources.read_epc(cfg)
    assert epc is not None and len(epc) > 0
    with_epc, report = attach_epc(clean, epc, cfg["epc"]["match"], cfg["epc"]["fuzzy_threshold"])
    assert len(with_epc) == len(clean)
    assert 0.5 < report["overall"] <= 1.0
    assert set(report["by_type"]) <= {"D", "S", "T", "F"}

    mf, _ = build_model_features(cfg, clean, ring[1], with_epc)
    cols = mf.attrs["feature_columns"]
    assert set(EPC_FEATURES) <= set(cols)
    used = mf[mf["split"] != "none"]
    assert used["floor_area"].notna().mean() > 0.5
    # Floor area carries real signal (the generator prices on it).
    ok = used["floor_area"].notna()
    assert np.corrcoef(np.log(used.loc[ok, "floor_area"]), used.loc[ok, "target"])[0, 1] > 0.2

    off, _ = build_model_features(cfg.with_overrides({"epc.use": False}), clean, ring[1], with_epc)
    assert not set(EPC_FEATURES) & set(off.attrs["feature_columns"])
