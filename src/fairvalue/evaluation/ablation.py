"""Ablation study: do data decisions matter more than model choice? (proposal 7.5)

Each ablation flips ONE decision relative to a reference configuration and is
scored on the SAME out-of-time test set. We report the change in MdAPE with a
95% paired-bootstrap interval, and compare the size of every data effect with
the effect of swapping the model family.

To keep the study affordable, every variant (including the reference) uses the
faster `ablation:` settings from the config; variants that only toggle feature
columns, the target transform or the training window reuse the prepared data.
"""

from __future__ import annotations

import gc
import glob
import json
import logging
import time
from dataclasses import dataclass, field

import numpy as np

from fairvalue.config import Config
from fairvalue.data.epc_match import run_matching_experiment
from fairvalue.data.features import assign_splits, feature_columns, use_epc
from fairvalue.evaluation.harness import evaluate, fmt_pct, paired_bootstrap_mdape
from fairvalue.models.fairvalue_model import FairValueModel

log = logging.getLogger(__name__)


@dataclass
class Variant:
    label: str
    overrides: dict = field(default_factory=dict)


@dataclass
class Ablation:
    key: str
    title: str
    question: str
    variants: list[Variant]
    needs_epc: bool = False
    kind: str = "data"  # data | model | ladder
    effect_vs: str | None = None  # measure the effect against this variant instead of the reference


REF = Variant("Reference", {})

ABLATIONS = [
    Ablation("1", "PPD category", "The cost or benefit of strict cleaning",
             [Variant("Category A only (reference)"), Variant("Category A + B", {"cleaning.categories": ["A", "B"]})]),
    Ablation("2", "Outlier rule", "How sensitive results are to trimming",
             [Variant("Hard limits + robust MAD (reference)"), Variant("Hard limits only", {"cleaning.outlier_rule": "hard"}),
              Variant("No outlier rule", {"cleaning.outlier_rule": "none"})]),
    Ablation("3", "EPC enrichment", "The value of floor area and energy data",
             [Variant("EPC on (reference)"), Variant("EPC off", {"epc.use": "off"})], needs_epc=True),
    Ablation("4", "Address matching", "The trade between match precision and coverage",
             [Variant("Fuzzy with number guard (reference)"), Variant("Strict exact match", {"epc.match": "strict"})],
             needs_epc=True),
    Ablation("5", "Neighbourhood features", "Whether deprivation data adds signal",
             [Variant("IoD 2025 on (reference)"), Variant("IoD 2025 off", {"features.neighbourhood": False})]),
    Ablation("6", "Training window", "How far back relevant history reaches",
             [Variant("Since 2010, ~15 years (reference)"), Variant("Since 1995, ~30 years", {"split.train_start": "1995-01-01"}),
              Variant("10 years", {"split.train_years": 10}), Variant("5 years", {"split.train_years": 5}),
              Variant("3 years", {"split.train_years": 3})]),
    Ablation("7", "Index adjustment (rung B)", "The effect of modelling relative to the market",
             [Variant("Index on (reference)"), Variant("Index off", {"index.use": False})]),
    Ablation("8", "Target transform", "Whether the log transform helps",
             [Variant("Log target (reference)"), Variant("Raw target", {"model.target": "raw"})]),
    Ablation("9", "Edge effect", "Whether boundary sales help or hurt (both rows use 2010+ history so the 70 km "
             "variant fits in 15 GB of memory; the effect is the difference between the two rows)",
             [Variant("Train inside 50 km, history from 2010", {"data_window.start": "2010-01-01"}),
              Variant("Train on 70 km ring, history from 2010",
                      {"data_window.start": "2010-01-01", "catchment.train_ring_km": 70})],
             effect_vs="Train inside 50 km, history from 2010"),
    Ablation("H", "Sale-history depth", "Whether pre-2010 sales help as history (index and repeat sales)",
             [Variant("History from 1995 (reference)"), Variant("History from 2010 only", {"data_window.start": "2010-01-01"})]),
    Ablation("C", "Repeat-sale features (rung C)", "How much a property's own sale history adds",
             [Variant("Repeat-sale on (reference)"), Variant("Repeat-sale off", {"features.repeat_sale": False})]),
    Ablation("M", "Model family", "Effect of changing the algorithm, data held fixed",
             [Variant("LightGBM (reference)"), Variant("HistGradientBoosting", {"model.family": "hgb"}),
              Variant("Linear (ridge)", {"model.family": "ridge"}), Variant("Area median", {"model.family": "area_median"})],
             kind="model"),
    Ablation("L", "Modelling ladder", "What each committed rung adds",
             [Variant("Rung A: trees on log price", {"index.use": False, "features.repeat_sale": False}),
              Variant("Rung B: + local index target", {"features.repeat_sale": False}),
              Variant("Rung C: + repeat-sale features (reference)")], kind="ladder"),
]

# Settings that change the prepared data (everything else only changes columns/target/splits/model).
DATA_SECTIONS = ["sources", "catchment", "data_window", "cleaning", "epc", "index"]


def ablation_reference(cfg: Config) -> Config:
    a = cfg["ablation"]
    return cfg.with_overrides({"model.lgbm.learning_rate": a["learning_rate"], "model.refit": a["refit"]})


def data_key(cfg: Config) -> str:
    f = {k: v for k, v in cfg["features"].items() if k not in ("neighbourhood", "repeat_sale")}
    return cfg.fingerprint(*DATA_SECTIONS) + Config({"f": f, "c": cfg["split"]["calib_start"], "v": 3}).fingerprint()


class AblationRunner:
    def __init__(self, cfg: Config, prepare_fn=None):
        from fairvalue.pipeline import prepare

        self.base = ablation_reference(cfg)
        self.prepare = prepare_fn or prepare
        self.cache: dict[str, object] = {}
        self.ref_ape: np.ndarray | None = None
        self.out_dir = cfg.path("reports")
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.results_path = self.out_dir / "ablation_results.json"
        self.results: dict = json.loads(self.results_path.read_text(encoding="utf-8")) if self.results_path.exists() else {}

    def _prepared(self, cfg: Config):
        key = data_key(cfg)
        if key not in self.cache:
            self.cache.clear()  # one prepared dataset at a time: each is several GB on real data
            gc.collect()
            self.cache[key] = self.prepare(cfg)
        return self.cache[key]

    def run_variant(self, variant: Variant) -> dict:
        cfg = self.base.with_overrides(variant.overrides)
        fp = cfg.fingerprint()
        done = self.results.get(fp)
        if done and (self.out_dir / done.get("ape_file", "missing")).exists():
            return done  # resume: this exact configuration was already scored
        t = time.time()
        prep = self._prepared(cfg)
        mf = prep.mf.copy(deep=False)
        epc_available = prep.epc_report is not None
        feats = feature_columns(cfg, epc_available)
        if cfg["model"]["target"] != "log":
            mf["target"] = mf["price"].to_numpy(float) / np.exp(mf["log_index_row"].to_numpy(float))
        mf["split"] = assign_splits(cfg, mf)
        if cfg["model"]["family"] in ("hgb", "ridge"):
            cfg = cfg.with_overrides({"model.max_train_rows": self.base["ablation"]["max_rows_other_families"]})
        model = FairValueModel(cfg, feats).fit(mf)
        res = evaluate(model, mf, variant.label, segments=False)
        test = mf[mf["split"] == "test"]
        ape = res.ape(test)
        ape_file = self.out_dir / f"ape_{fp}.npy"
        np.save(ape_file, ape.astype(np.float32))
        rec = {"label": variant.label, "overrides": variant.overrides, "metrics": res.metrics,
               "n_train": int((mf["split"] == "train").sum()), "seconds": round(time.time() - t, 1),
               "ape_file": ape_file.name}
        self.results[fp] = rec
        self.results_path.write_text(json.dumps(self.results, indent=2, default=str), encoding="utf-8")
        log.info("%s: MdAPE %.4f (%.0fs)", variant.label, res.metrics["mdape"], rec["seconds"])
        return rec

    def run(self, only: list[str] | None = None) -> dict:
        ref = self.run_variant(REF)
        self.ref_ape = np.load(self.out_dir / ref["ape_file"])
        summary = {"reference": ref, "ablations": []}
        # Check the files, not the prepared data: loading a multi-GB dataset just to ask is wasteful.
        epc_on = use_epc(self.base) and bool(glob.glob(str(self.base.raw_file("epc_glob"))))
        selected = [ab for ab in ABLATIONS if (not only or ab.key in only) and (epc_on or not ab.needs_epc)]
        if not epc_on and (not only or "4" in only):
            self.matching = self.matching_experiment()
        # Pass 1: score every variant, grouped so each prepared dataset is built once.
        ref_key = data_key(self.base)
        todo = [v for ab in selected for v in ab.variants]
        keys = {id(v): data_key(self.base.with_overrides(v.overrides)) for v in todo}
        todo.sort(key=lambda v: (keys[id(v)] != ref_key, keys[id(v)]))  # reference data first, then grouped
        for v in todo:
            self.run_variant(v)
        # Pass 2: assemble the report from the (now cached) results.
        for ab in ABLATIONS:
            if only and ab.key not in only:
                continue
            entry = {"key": ab.key, "title": ab.title, "question": ab.question, "kind": ab.kind, "variants": [],
                     "effect_vs": ab.effect_vs}
            if ab.needs_epc and not epc_on:
                entry["skipped"] = ("EPC bulk data is not available in this build (it needs a free personal "
                                    "sign-in). Run with EPC files in data/raw/epc/ to measure this effect.")
                if ab.key == "4":
                    entry["matching_experiment"] = getattr(self, "matching", None) or self.matching_experiment()
                summary["ablations"].append(entry)
                continue
            for v in ab.variants:
                rec = self.run_variant(v)
                ape = np.load(self.out_dir / rec["ape_file"])
                lo, hi = paired_bootstrap_mdape(self.ref_ape, ape, self.base["ablation"]["bootstrap"])
                entry["variants"].append({**rec, "label": v.label, "delta_mdape": rec["metrics"]["mdape"] - ref["metrics"]["mdape"],
                                          "delta_ci": [lo, hi]})
            summary["ablations"].append(entry)
            (self.out_dir / "ablation_summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
        (self.out_dir / "ablation_summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
        (self.out_dir / "ablation_report.md").write_text(ablation_markdown(summary, self.base), encoding="utf-8")
        _plot_effects(summary, self.out_dir / "ablation_effects.png")
        return summary

    def matching_experiment(self) -> list[dict]:
        """Strict vs fuzzy matching on a SIMULATED golden sample built from real sale addresses."""
        recent = self._prepared(self.base).recent
        sample = recent.sample(min(200_000, len(recent)), random_state=0)
        df = run_matching_experiment(sample, n=20_000, seed=0, threshold=self.base["epc"]["fuzzy_threshold"])
        return df.to_dict(orient="records")


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def _effect_size(entry: dict) -> float:
    base = next((v for v in entry.get("variants", []) if v["label"] == entry.get("effect_vs")), None)
    if base is not None:
        return max(abs(v["metrics"]["mdape"] - base["metrics"]["mdape"]) for v in entry["variants"])
    deltas = [abs(v["delta_mdape"]) for v in entry.get("variants", []) if "(reference)" not in v["label"]]
    return max(deltas) if deltas else float("nan")


def ablation_markdown(summary: dict, cfg: Config) -> str:
    ref = summary["reference"]["metrics"]
    lines = ["# Ablation report: do data decisions matter more than model choice?", "",
             "Every row changes exactly one decision relative to the reference configuration and is scored on the "
             "same out-of-time test set (" + f"{cfg['split']['test_start']} to {cfg['split']['test_end']}, "
             f"{ref['n']:,} sales). For speed, all variants use learning rate {cfg['ablation']['learning_rate']} and no "
             "refit, so absolute numbers are slightly worse than the final model; the *differences* are what matter.",
             "", f"Reference MdAPE: **{fmt_pct(ref['mdape'], 2)}**, within ±10%: {fmt_pct(ref['within_10'])}, "
             f"80% coverage: {fmt_pct(ref['coverage_80'])}, 90% coverage: {fmt_pct(ref['coverage_90'])}.", "",
             "ΔMdAPE is in percentage points (pp); negative = better than the reference. The 95% interval comes from a "
             "paired bootstrap over test sales.", ""]
    ranking = []
    for e in summary["ablations"]:
        lines += [f"## {e['key']}. {e['title']}", "", f"*{e['question']}.*", ""]
        if e.get("skipped"):
            lines += [f"> Not run: {e['skipped']}", ""]
            if e.get("matching_experiment"):
                lines += ["Matcher check on a **simulated** golden sample (20,000 real sale addresses rewritten the way "
                          "EPC assessors write them, plus a decoy neighbouring flat for each):", "",
                          "| Method | Precision | Recall | Flat precision | Flat recall |", "|---|---:|---:|---:|---:|"]
                for r in e["matching_experiment"]:
                    lines.append(f"| {r['method']} | {fmt_pct(r['precision'])} | {fmt_pct(r['recall'])} | "
                                 f"{fmt_pct(r['flat_precision'])} | {fmt_pct(r['flat_recall'])} |")
                lines.append("")
            continue
        lines += ["| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |",
                  "|---|---:|---:|---:|---|---:|---:|---:|---:|---:|"]
        for v in e["variants"]:
            m = v["metrics"]
            ci = v["delta_ci"]
            lines.append(f"| {v['label']} | {v['n_train']:,} | {fmt_pct(m['mdape'], 2)} | {100 * v['delta_mdape']:+.2f} | "
                         f"[{100 * ci[0]:+.2f}, {100 * ci[1]:+.2f}] | {fmt_pct(m['within_10'])} | {fmt_pct(m['within_20'])} | "
                         f"{fmt_pct(m['coverage_80'])} | {fmt_pct(m['coverage_90'])} | {fmt_pct(m['width_80'], 0)} |")
        lines.append("")
        if e["kind"] == "data":
            ranking.append((e["title"], "data decision", _effect_size(e)))
        elif e["kind"] == "model":  # each model swap is its own yardstick
            for v in e["variants"]:
                if "(reference)" not in v["label"]:
                    ranking.append((f"Model: LightGBM -> {v['label']}", "model swap", abs(v["delta_mdape"])))
    ranking.sort(key=lambda r: -r[2] if np.isfinite(r[2]) else 0)
    lines += ["## Summary: size of each effect", "",
              "Largest |ΔMdAPE| among each data decision's alternatives, next to each model swap:", "",
              "| Change | Type | Largest |ΔMdAPE| (pp) |", "|---|---|---:|"]
    lines += [f"| {t} | {k} | {100 * s:.2f} |" for t, k, s in ranking]
    swaps = {t: s for t, k, s in ranking if k == "model swap"}
    data = [(t, s) for t, k, s in ranking if k == "data decision"]
    lines.append("")
    for t, s_model in swaps.items():
        bigger = [d for d, s in data if s > s_model]
        lines.append(f"- Data decisions with a larger effect than **{t.split('-> ')[-1]}** "
                     f"({100 * s_model:.2f} pp): **{', '.join(bigger) if bigger else 'none'}**.")
    lines += ["", "Reading: a swap to another tree ensemble is the fair comparison for 'model choice'; the linear "
              "model and the area median show how much any flexible learner adds.", "",
              "![Effect sizes](ablation_effects.png)", ""]
    return "\n".join(lines) + "\n"


def _plot_effects(summary: dict, path) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    rows = []
    for e in summary["ablations"]:
        for v in e.get("variants", []):
            if "(reference)" in v["label"] or e["kind"] == "ladder":
                continue
            rows.append((f"{e['title']}: {v['label']}", 100 * v["delta_mdape"], e["kind"], v["delta_ci"]))
    if not rows:
        return
    rows.sort(key=lambda r: r[1])
    fig, ax = plt.subplots(figsize=(9, 0.38 * len(rows) + 1.2))
    colors = ["#2a6f97" if k == "data" else "#c44536" for _, _, k, _ in rows]
    y = np.arange(len(rows))
    ax.barh(y, [r[1] for r in rows], color=colors)
    err = np.array([[r[1] - 100 * r[3][0], 100 * r[3][1] - r[1]] for r in rows]).T
    ax.errorbar([r[1] for r in rows], y, xerr=np.clip(err, 0, None), fmt="none", ecolor="#333", capsize=2, lw=0.8)
    ax.set_yticks(y, [r[0] for r in rows], fontsize=8)
    ax.axvline(0, color="#333", lw=0.8)
    ax.set_xlabel("Change in median absolute % error vs reference (pp; negative = better)")
    ax.set_title("Ablations: data decisions (blue) vs model family (red)")
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
