"""Evaluation harness.

It accepts anything with `predict_frame(df) -> [pred, lo80, hi80, lo90, hi90]`
(contract 4), scores it on the fixed out-of-time test period and returns headline
metrics plus segment tables - never just one number (proposal section 7.4).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from fairvalue.evaluation.metrics import price_metrics, segment_table

SEGMENTS = ["property_type", "price_band", "distance_band", "new_build", "tenure", "repeat_sale", "borough"]


@dataclass
class EvalResult:
    name: str
    metrics: dict
    segments: dict[str, pd.DataFrame] = field(default_factory=dict)
    predictions: pd.DataFrame | None = None
    calib_metrics: dict | None = None

    def ape(self, test: pd.DataFrame) -> np.ndarray:
        return (np.abs(self.predictions["pred"] - test["price"]) / test["price"]).to_numpy()


def evaluate(model, mf: pd.DataFrame, name: str = "model", segments: bool = True) -> EvalResult:
    test = mf[mf["split"] == "test"]
    pred = model.predict_frame(test)
    res = EvalResult(name=name, metrics=price_metrics(test["price"], pred), predictions=pred)
    calib = mf[mf["split"] == "calib"]
    if len(calib):
        res.calib_metrics = price_metrics(calib["price"], model.predict_frame(calib))
    if segments:
        res.segments = {by: segment_table(test, pred, by, min_n=30 if by != "borough" else 200) for by in SEGMENTS}
    return res


def paired_bootstrap_mdape(ape_a: np.ndarray, ape_b: np.ndarray, reps: int = 200, seed: int = 0) -> tuple[float, float]:
    """95% interval for MdAPE(b) - MdAPE(a) on the same test rows (resampled together)."""
    rng = np.random.default_rng(seed)
    n = len(ape_a)
    diffs = np.empty(reps)
    batch = 20
    for start in range(0, reps, batch):
        k = min(batch, reps - start)
        idx = rng.integers(0, n, size=(k, n))
        diffs[start:start + k] = np.median(ape_b[idx], axis=1) - np.median(ape_a[idx], axis=1)
    return float(np.percentile(diffs, 2.5)), float(np.percentile(diffs, 97.5))


def fmt_pct(x: float, digits: int = 1) -> str:
    return "n/a" if x is None or not np.isfinite(x) else f"{100 * x:.{digits}f}%"


def metrics_markdown_row(name: str, m: dict) -> str:
    return (f"| {name} | {m['n']:,} | {fmt_pct(m['mdape'])} | {fmt_pct(m['within_10'])} | {fmt_pct(m['within_20'])} | "
            f"{fmt_pct(m.get('coverage_80', np.nan))} | {fmt_pct(m.get('coverage_90', np.nan))} | "
            f"{fmt_pct(m.get('width_80', np.nan), 0)} |")


METRICS_HEADER = ("| Model | Test sales | MdAPE | Within ±10% | Within ±20% | 80% coverage | 90% coverage | "
                  "80% width |\n|---|---:|---:|---:|---:|---:|---:|---:|")


def segment_markdown(table: pd.DataFrame, by: str) -> str:
    lines = [f"| {by.replace('_', ' ').title()} | n | MdAPE | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for _, r in table.iterrows():
        lines.append(f"| {r[by]} | {int(r['n']):,} | {fmt_pct(r['mdape'])} | {fmt_pct(r['within_10'])} | "
                     f"{fmt_pct(r['within_20'])} | {fmt_pct(r['coverage_80'])} | {fmt_pct(r['coverage_90'])} | "
                     f"{fmt_pct(r['width_80'], 0)} |")
    return "\n".join(lines)


def evaluation_report(results: list[EvalResult], main: EvalResult, importance: pd.Series | None,
                      context: dict) -> str:
    """Markdown report: headline table, segment tables, coverage and feature importance."""
    out = ["# Evaluation report", "",
           f"Out-of-time test period **{context['test_start']} to {context['test_end']}** "
           f"(calibration {context['calib_start']} onwards, training before). Test set: category A sales, "
           f"standard property types, inside {context['radius_km']} km of {context['centre']}. "
           "The test set is identical for every model and every ablation.", "",
           "## Headline", "", METRICS_HEADER]
    out += [metrics_markdown_row(r.name, r.metrics) for r in results]
    out += ["", "MdAPE = median absolute percentage error. Coverage = share of test sales inside the interval "
            "(nominal 80% / 90%). Width = median of (upper - lower) / point estimate.", ""]
    if main.calib_metrics:
        out += [f"Calibration-period coverage (should be ~nominal by construction): "
                f"80% -> {fmt_pct(main.calib_metrics['coverage_80'])}, 90% -> {fmt_pct(main.calib_metrics['coverage_90'])}.", ""]
    out += ["## Segment tables (main model)", ""]
    for by, table in main.segments.items():
        if len(table):
            out += [f"### By {by.replace('_', ' ')}", "", segment_markdown(table, by), ""]
    if importance is not None:
        out += ["## Feature importance (share of total gain)", "", "| Feature | Gain share |", "|---|---:|"]
        out += [f"| {k} | {fmt_pct(v)} |" for k, v in importance.head(20).items()]
    return "\n".join(out) + "\n"
