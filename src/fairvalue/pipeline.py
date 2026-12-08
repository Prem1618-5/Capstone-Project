"""One-command pipeline: raw data -> clean_sales -> model_features -> evaluated model
-> production model -> artifacts for the API and web app.

    fairvalue run --config base        # real data (after `fairvalue download`)
    fairvalue run --config synthetic   # offline demo / CI
"""

from __future__ import annotations

import gc
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from fairvalue import ATTRIBUTION, DISCLAIMER, __version__
from fairvalue.config import Config
from fairvalue.data import sources
from fairvalue.data.cleaning import clean_sales, load_ring_sales
from fairvalue.data.contracts import check_area_index, check_clean_sales, check_model_features
from fairvalue.data.epc_match import attach_epc
from fairvalue.data.features import (
    EPC_FEATURES,
    IMD_FEATURES,
    LEVELS,
    assign_splits,
    build_model_features,
    trailing_group_sum,
    use_epc,
)
from fairvalue.evaluation.harness import EvalResult, evaluate, evaluation_report
from fairvalue.models.fairvalue_model import FairValueModel
from fairvalue.models.price_index import growth_stats, lookup_log_index, month_id
from fairvalue.provenance import ProvenanceLog

log = logging.getLogger(__name__)


@dataclass
class Prepared:
    cfg: Config
    geo: pd.DataFrame
    recent: pd.DataFrame  # cleaned history rows from the last 3 years (full clean table is dropped)
    prov: ProvenanceLog
    mf: pd.DataFrame
    idx: pd.DataFrame
    epc_report: dict | None

    @property
    def features(self) -> list[str]:
        return self.mf.attrs["feature_columns"]


def _prep_cache_dir(cfg: Config):
    from fairvalue.evaluation.ablation import data_key

    return cfg.path("interim") / f"prepared_{data_key(cfg)}"


def _save_prepared(prep: Prepared) -> None:
    d = _prep_cache_dir(prep.cfg)
    d.mkdir(parents=True, exist_ok=True)
    prep.mf.to_parquet(d / "mf.parquet", index=False)
    prep.idx.to_parquet(d / "idx.parquet", index=False)
    prep.recent.to_parquet(d / "recent.parquet", index=False)
    prep.geo.to_parquet(d / "geo.parquet", index=False)
    prep.prov.save(d / "provenance.json")
    meta = {"feature_columns": prep.mf.attrs["feature_columns"], "epc_report": prep.epc_report}
    (d / "prepared.json").write_text(json.dumps(meta, default=str), encoding="utf-8")  # written last = cache complete


def _load_prepared(cfg: Config) -> Prepared | None:
    from fairvalue.data.cleaning import _load_prov

    d = _prep_cache_dir(cfg)
    if not (d / "prepared.json").exists():
        return None
    meta = json.loads((d / "prepared.json").read_text(encoding="utf-8"))
    mf = pd.read_parquet(d / "mf.parquet")
    mf.attrs["feature_columns"] = meta["feature_columns"]
    log.info("Loaded prepared data from cache %s (%d rows)", d.name, len(mf))
    return Prepared(cfg, pd.read_parquet(d / "geo.parquet"), pd.read_parquet(d / "recent.parquet"),
                    _load_prov(d / "provenance.json"), mf, pd.read_parquet(d / "idx.parquet"), meta["epc_report"])


def prepare(cfg: Config, use_cache: bool = True) -> Prepared:
    """Clean -> (EPC) -> features. Cached on disk per data configuration, so a restart or a
    later ablation with the same data settings skips straight to modelling."""
    if use_cache and (cached := _load_prepared(cfg)) is not None:
        return cached
    t = time.time()
    ring, geo, load_prov = load_ring_sales(cfg, use_cache=use_cache)
    clean, prov = clean_sales(cfg, ring, geo, load_prov)
    del ring
    log.info("clean_sales: %d rows (%.0fs)", len(clean), time.time() - t)

    epc_feats, epc_report = None, None
    epc = sources.read_epc(cfg) if use_epc(cfg) else None
    if epc is not None:
        with_epc, epc_report = attach_epc(clean, epc, cfg["epc"]["match"], cfg["epc"]["fuzzy_threshold"])
        epc_feats = with_epc[["transaction_id", *EPC_FEATURES]]
        prov.note(f"EPC match rate (all sales): {epc_report['overall']:.1%} using {cfg['epc']['match']} matching")
    else:
        prov.note("EPC enrichment not used in this run (no EPC bulk files found or disabled).")

    check_clean_sales(clean)
    mf, idx = build_model_features(cfg, clean, geo, epc_feats)
    # Keep only recent cleaned rows (comparables, matching experiment); the full table is no longer needed.
    end = pd.Timestamp(cfg["data_window"]["end"])
    recent = clean[clean["in_history"] & (clean["date"] > end - pd.DateOffset(years=3))].copy()
    del clean
    gc.collect()
    check_model_features(mf)
    check_area_index(idx)
    log.info("model_features: %d rows, %d features (%.0fs)", len(mf), len(mf.attrs["feature_columns"]),
             time.time() - t)
    prep = Prepared(cfg, geo, recent, prov, mf, idx, epc_report)
    if use_cache:
        _save_prepared(prep)
    return prep


# ---------------------------------------------------------------------------
# Evaluation and production fits
# ---------------------------------------------------------------------------
def fit_and_evaluate(prep: Prepared, baselines: bool = True) -> tuple[FairValueModel, list[EvalResult]]:
    cfg, mf = prep.cfg, prep.mf
    results = []
    if baselines:
        for fam, label in [("area_median", "Baseline: area median by type"), ("ridge", "Baseline: linear (ridge)")]:
            c = cfg.with_overrides({"model.family": fam})
            sub = mf
            if fam == "ridge":  # a linear model does not need every row
                c = c.with_overrides({"model.max_train_rows": 1_000_000})
            m = FairValueModel(c, prep.features).fit(sub)
            results.append(evaluate(m, mf, label, segments=False))
            log.info("%s: %s", label, results[-1].metrics)
    model = FairValueModel(cfg, prep.features).fit(mf)
    main = evaluate(model, mf, "Fair-value engine (LightGBM, rungs A+B+C, conformal D)")
    results.append(main)
    log.info("main: %s", main.metrics)
    return model, results


def production_splits(cfg: Config, mf: pd.DataFrame) -> pd.DataFrame:
    """Final model: train on everything before the latest `calib_months`, calibrate on them."""
    end = pd.Timestamp(cfg["data_window"]["end"]) + pd.Timedelta(days=1)
    calib_start = end - pd.DateOffset(months=int(cfg["production"]["calib_months"]))
    pc = cfg.with_overrides({"split.calib_start": str(calib_start.date()), "split.test_start": str(end.date()),
                             "split.test_end": str(end.date())})
    out = mf.copy(deep=False)  # copy-on-write: only the new split column is materialised
    out["split"] = assign_splits(pc, out)
    return out


def fit_production(prep: Prepared) -> tuple[FairValueModel, pd.DataFrame]:
    mf_p = production_splits(prep.cfg, prep.mf)
    model = FairValueModel(prep.cfg, prep.features).fit(mf_p)
    return model, mf_p


# ---------------------------------------------------------------------------
# Artifacts for the service layer
# ---------------------------------------------------------------------------
def serving_month(cfg: Config) -> pd.Period:
    end = pd.Period(pd.Timestamp(cfg["data_window"]["end"]), freq="M")
    return end + 1 + int(cfg["features"]["as_of_lag_months"])


def latest_area_levels(prep: Prepared, month: pd.Period) -> pd.DataFrame:
    mf, cfg = prep.mf, prep.cfg
    hist = mf[mf["in_history"]].copy()
    pt = hist["property_type"].astype("string")
    hist["postcode_type"] = (hist["postcode"].astype("string") + "|" + pt).astype(str)
    hist["sector_type"] = (hist["sector"].astype("string") + "|" + pt).astype(str)
    value = np.log(hist["price"].to_numpy(float)) - hist["log_index_row"].to_numpy(float)
    hm = month_id(hist["month"])
    q_id = int(month_id(pd.Series([month]))[0])
    lag = int(cfg["features"]["as_of_lag_months"])
    rows = []
    for level, window_key, k in LEVELS:
        keys = hist[level].astype(str).unique()
        s, n = trailing_group_sum(hist[level].astype(str).to_numpy(), hm, value, keys,
                                  np.full(len(keys), q_id), int(cfg["features"][window_key]), lag)
        part = pd.DataFrame({"level": level, "key": keys, "value": (s / (n + k)).astype("float32"), "n": n.astype("int32")})
        rows.append(part[part["n"] > 0])
    sec_keys = hist["sector"].astype(str).unique()
    s12, n12 = trailing_group_sum(hist["sector"].astype(str).to_numpy(), hm, value, sec_keys,
                                  np.full(len(sec_keys), q_id), 12, lag)
    p12 = pd.DataFrame({"level": "sector_12m", "key": sec_keys, "value": (s12 / (n12 + 5.0)).astype("float32"), "n": n12.astype("int32")})
    rows.append(p12[p12["n"] > 0])
    return pd.concat(rows, ignore_index=True)


def area_prices(prep: Prepared, model: FairValueModel, mf_p: pd.DataFrame, month: pd.Period) -> pd.DataFrame:
    """Median fair value (and bands) of the last 12 months' sales per district x type,
    moved to the serving month with the local index."""
    end = pd.Timestamp(prep.cfg["data_window"]["end"])
    recent = mf_p[mf_p["in_eval"] & (mf_p["date"] > end - pd.DateOffset(months=12))]
    pred = model.predict_frame(recent)
    if prep.cfg["index"]["use"]:
        now_idx = lookup_log_index(prep.idx, recent.assign(month=month))
        factor = np.exp(now_idx - recent["log_index_row"].to_numpy(float))
    else:
        factor = np.ones(len(recent))
    pred = pred.mul(factor, axis=0)
    d = pd.concat([recent[["district", "lad", "lad_name"]], recent["property_type"].astype(str), pred], axis=1)
    agg = d.groupby(["district", "property_type"]).agg(
        lad=("lad", lambda s: s.mode().iat[0]), lad_name=("lad_name", lambda s: s.mode().iat[0]),
        n_sales_12m=("pred", "size"), price_mid=("pred", "median"), lo80=("lo80", "median"),
        hi80=("hi80", "median"), lo90=("lo90", "median"), hi90=("hi90", "median")).reset_index()
    return agg


def export_artifacts(prep: Prepared, model: FairValueModel, mf_p: pd.DataFrame, results: list[EvalResult]) -> dict:
    from fairvalue.invest.rent import build_rent_tables
    from fairvalue.invest.scorecard import build_scorecard, district_neighbourhood, read_land_value

    cfg = prep.cfg
    out = cfg.path("artifacts")
    out.mkdir(parents=True, exist_ok=True)
    month = serving_month(cfg)
    radius = cfg["catchment"]["radius_km"]

    model.save(out / "model")

    hist = prep.recent
    street_of = (prep.mf.loc[prep.mf["in_history"], ["postcode", "street"]]
                 .groupby("postcode")["street"].agg(lambda s: s.mode().iat[0]))
    # Live postcodes only (terminated ones fall back to their sector centroid in the service).
    live = ~prep.geo["terminated"].fillna(False).astype(bool)
    geo = prep.geo[(prep.geo["dist_km"] <= radius) & live].copy()
    geo["street_key"] = geo["postcode"].map(street_of)
    for c in ["easting", "northing", "lat", "lon", "dist_km", "imd_decile", *IMD_FEATURES]:
        geo[c] = geo[c].astype("float32")
    geo_cols = ["postcode", "sector", "district", "lad", "lad_name", "easting", "northing", "lat", "lon", "dist_km",
                "street_key", "imd_decile", *IMD_FEATURES]
    geo[geo_cols].to_parquet(out / "geo_postcodes.parquet", index=False)

    lads = set(geo["lad"].dropna()) | {"ALL"}
    idx = prep.idx[prep.idx["lad"].isin(lads)].copy()
    idx["month"] = idx["month"].astype(str)
    idx.to_parquet(out / "area_index.parquet", index=False)

    latest_area_levels(prep, month).to_parquet(out / "area_levels.parquet", index=False)

    end = pd.Timestamp(cfg["data_window"]["end"])
    comp = hist[(hist["dist_km"] <= radius) & (hist["date"] > end - pd.DateOffset(months=12))]
    comp = comp[["date", "price", "street", "sector", "district", "property_type", "tenure", "new_build"]]
    comp.sort_values("date", ascending=False).to_parquet(out / "comparables.parquet", index=False)

    prices = area_prices(prep, model, mf_p, month)
    growth = growth_stats(prep.idx)
    rent_bed, rent_type, rent_meta = build_rent_tables(cfg)
    neigh = district_neighbourhood(prep.geo, radius)
    scorecard = build_scorecard(prices, growth, rent_type, neigh, read_land_value(cfg))
    rent_bed.to_parquet(out / "rent_by_bedroom.parquet", index=False)
    rent_type.to_parquet(out / "rent_by_type.parquet", index=False)
    scorecard.to_parquet(out / "scorecard.parquet", index=False)

    main = results[-1]
    meta = {
        "version": __version__, "config": cfg["mode"] if cfg["mode"] == "synthetic" else "base",
        "mode": cfg["mode"], "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_start": cfg["data_window"]["start"], "data_end": cfg["data_window"]["end"],
        "serving_month": str(month), "catchment": cfg["catchment"],
        "split": cfg["split"], "features": prep.features, "epc_used": any(f in prep.features for f in EPC_FEATURES),
        "n_train_production": int((mf_p["split"].isin(["train", "inner_valid"])).sum()),
        "n_calib_production": int((mf_p["split"] == "calib").sum()),
        "metrics": main.metrics, "baselines": {r.name: r.metrics for r in results[:-1]},
        "segments": {k: v.to_dict(orient="records") for k, v in main.segments.items() if k != "borough"},
        "rent_meta": rent_meta, "attribution": ATTRIBUTION, "disclaimer": DISCLAIMER,
    }
    (out / "meta.json").write_text(json.dumps(_json_safe(meta), indent=2, default=str, allow_nan=False), encoding="utf-8")
    log.info("Artifacts written to %s", out)
    return meta


def _json_safe(obj):
    """Replace NaN/inf with None recursively so the file is strict JSON."""
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        return float(obj) if np.isfinite(obj) else None
    if isinstance(obj, np.integer):
        return int(obj)
    return obj


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------
def write_reports(prep: Prepared, model: FairValueModel, results: list[EvalResult]) -> None:
    cfg = prep.cfg
    rep = cfg.path("reports")
    rep.mkdir(parents=True, exist_ok=True)
    prep.prov.save(rep / "provenance.json")
    imp = model.estimator.feature_importance() if hasattr(model.estimator, "feature_importance") else None
    s = cfg["split"]
    ctx = {"test_start": s["test_start"], "test_end": s["test_end"], "calib_start": s["calib_start"],
           "radius_km": cfg["catchment"]["radius_km"], "centre": cfg["catchment"]["name"]}
    (rep / "evaluation.md").write_text(evaluation_report(results, results[-1], imp, ctx), encoding="utf-8")
    payload = {r.name: {"metrics": r.metrics, "calib_metrics": r.calib_metrics,
                        "segments": {k: v.to_dict(orient="records") for k, v in r.segments.items()}}
               for r in results}
    (rep / "evaluation.json").write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    if prep.epc_report:
        (rep / "epc_match.json").write_text(json.dumps(prep.epc_report, indent=2, default=str), encoding="utf-8")
    # Coverage diagnostic: monthly coverage across the test period (drift check)
    test = prep.mf[prep.mf["split"] == "test"]
    pred = results[-1].predictions
    cov = pd.DataFrame({"month": test["month"].astype(str), "in80": (test["price"] >= pred["lo80"]) & (test["price"] <= pred["hi80"]),
                        "in90": (test["price"] >= pred["lo90"]) & (test["price"] <= pred["hi90"]),
                        "ape": (pred["pred"] - test["price"]).abs() / test["price"]})
    monthly = cov.groupby("month").agg(n=("in80", "size"), coverage_80=("in80", "mean"),
                                       coverage_90=("in90", "mean"), mdape=("ape", "median")).reset_index()
    monthly.to_csv(rep / "coverage_by_month.csv", index=False)


STRESS_SPLIT = {"split.calib_start": "2022-04-01", "split.test_start": "2022-10-01", "split.test_end": "2023-09-30"}


def stress_test(cfg: Config) -> dict:
    """Exceptional-tier stretch: train before Apr 2022, calibrate Apr-Sep 2022, then test
    through the Oct 2022 - Sep 2023 rate shock (mini-budget, mortgage rates > 6%).

    Uses the ablation runner's faster settings and compares with the normal split.
    """
    from fairvalue.evaluation.ablation import ablation_reference
    from fairvalue.evaluation.harness import fmt_pct

    rows = {}
    for label, overrides in [("Normal split (test Aug 2025 - Jul 2026)", {}),
                             ("Rate-shock split (test Oct 2022 - Sep 2023)", STRESS_SPLIT)]:
        c = ablation_reference(cfg).with_overrides(overrides)
        prep = prepare(c)
        model = FairValueModel(c, prep.features).fit(prep.mf)
        res = evaluate(model, prep.mf, label)
        rows[label] = {"metrics": res.metrics, "calib_metrics": res.calib_metrics,
                       "by_type": res.segments["property_type"].to_dict(orient="records")}
        test, pr = prep.mf[prep.mf["split"] == "test"], res.predictions
        cov = test[["month"]].assign(in90=(test["price"] >= pr["lo90"]) & (test["price"] <= pr["hi90"]))
        rows[label]["coverage_90_by_month"] = cov.groupby(cov["month"].astype(str))["in90"].mean().round(3).to_dict()
        del prep
    rep = cfg.path("reports")
    rep.mkdir(parents=True, exist_ok=True)
    (rep / "stress_test.json").write_text(json.dumps(_json_safe(rows), indent=2, default=str), encoding="utf-8")
    lines = ["# Stress test: does the fair band hold through a rate shock?", "",
             "Both runs use the ablation settings (faster training); only the split dates differ.", "",
             "| Split | Test sales | MdAPE | Within ±10% | 80% coverage | 90% coverage | 80% width |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for label, r in rows.items():
        m = r["metrics"]
        lines.append(f"| {label} | {m['n']:,} | {fmt_pct(m['mdape'])} | {fmt_pct(m['within_10'])} | "
                     f"{fmt_pct(m['coverage_80'])} | {fmt_pct(m['coverage_90'])} | {fmt_pct(m['width_80'], 0)} |")
    lines += ["", "## 90% coverage by test month", "", "| Month | " + " | ".join(rows) + " |",
              "|---|" + "---:|" * len(rows)]
    months = sorted({mm for r in rows.values() for mm in r["coverage_90_by_month"]})
    for mm in months:
        cells = [fmt_pct(r["coverage_90_by_month"].get(mm, float("nan"))) for r in rows.values()]
        lines.append(f"| {mm} | " + " | ".join(cells) + " |")
    (rep / "stress_test.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rows


def export_benchmark(prep: Prepared) -> None:
    """Exceptional-tier stretch: an open benchmark table at coarse geography (no addresses,
    no postcode units) with the features, target and split labels. Written to data/processed/."""
    out = prep.cfg.path("processed")
    out.mkdir(parents=True, exist_ok=True)
    drop = {"transaction_id", "postcode", "street", "postcode_level", "postcode_n", "street_level", "street_n",
            "postcode_type", "postcode_type_level", "postcode_type_n"}
    cols = [c for c in prep.mf.columns if c not in drop]
    bench = prep.mf.loc[prep.mf["split"] != "none", cols].copy()
    bench["month"] = bench["month"].astype(str)
    bench.to_parquet(out / "benchmark_sector_level.parquet", index=False)
    log.info("Benchmark written: %d rows, %d columns", len(bench), len(cols))


def load_eval_results(cfg: Config) -> list[EvalResult]:
    """Rebuild evaluation results from reports/evaluation.json (written by `run`)."""
    payload = json.loads((cfg.path("reports") / "evaluation.json").read_text(encoding="utf-8"))
    return [EvalResult(name=name, metrics=r["metrics"], calib_metrics=r.get("calib_metrics"),
                       segments={k: pd.DataFrame(v) for k, v in r.get("segments", {}).items()})
            for name, r in payload.items()]


def export_only(cfg: Config) -> dict:
    """Production fit + artifacts, reusing the saved evaluation (resume after an interruption)."""
    prep = prepare(cfg)
    results = load_eval_results(cfg)
    prod, mf_p = fit_production(prep)
    return export_artifacts(prep, prod, mf_p, results)


def run(cfg: Config, baselines: bool = True, use_cache: bool = True) -> dict:
    t0 = time.time()
    prep = prepare(cfg, use_cache=use_cache)
    model, results = fit_and_evaluate(prep, baselines=baselines)
    write_reports(prep, model, results)
    del model
    for r in results:
        r.predictions = None
    gc.collect()
    prod, mf_p = fit_production(prep)
    meta = export_artifacts(prep, prod, mf_p, results)
    log.info("Pipeline finished in %.1f min", (time.time() - t0) / 60)
    return meta
