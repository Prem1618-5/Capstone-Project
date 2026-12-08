# fairvalue: Real Estate Price Prediction and Investment Optimization

**A data-centric AI system for fair property prices, rents and investment options within 50 km of central London.**
CSE-439 Capstone.

It answers *"What is a fair price or rent here, and is this a sensible investment?"* using only official UK open
data (HM Land Registry, ONS, OS, MHCLG). It is built on **31.8M** sales registered in England and Wales from 1995 to 2026, of which
**6.26M** clean sales lie inside the catchment. Instead of one opaque number it gives:
- a **fair price band** with locally adaptive, calibrated 80% and 90% normalized conformal intervals;
- an **area rent range** and a **gross yield range**;
- a **budget-constrained ranking** of best-value areas, with Pareto flags, robustness scores, and ILP portfolio construction.

The research question is data-centric: **do data decisions (cleaning, joins, outliers, features) move accuracy more
than the choice of model?** An ablation study with 95% paired-bootstrap confidence intervals measures it.

> Decision support, not financial advice. Yields are gross; rents are area-level; see [Limitations](#limitations).

---

## SDG alignment

| SDG | How this system serves it |
|---|---|
| **8 Decent Work and Economic Growth** | Free, open price and yield estimates let small landlords, first-time buyers and renters bargain on equal terms with paid tools. |
| **9 Industry, Innovation and Infrastructure** | An open, reproducible, provenance-logged AI pipeline over public registries that others can audit and reuse. |
| **11 Sustainable Cities and Communities** | Catchment-wide comparison of price, rent, growth and deprivation helps people find affordable areas across London's commuter belt. |

## What it does (mapped to the proposal)

| Proposal feature | Where | Notes |
|---|---|---|
| Fair price band (calibrated intervals) | `models/`, UI "Fair price" | L1 LightGBM (42 features) on index-adjusted log price + 5-fold **normalized split-conformal** 80/90% bands |
| Quote check (optional feature, included) | `service.quote_check` | Shows where an asking price sits against the band |
| Fair rent range | `invest/rent.py` | ONS quartiles by bedrooms and by property type, uplifted to the latest month (`2026-09`) |
| Gross yield range | `invest/scorecard.py` | Rent quartiles divided by the fair price band (`1,735` district × type cells) |
| Investment scorecard | `invest/scorecard.py` | Appreciation, volatility, yield, deprivation; land value as a context note only |
| Budget-constrained optimizer | `invest/optimizer.py` | Weighted sum, Pareto flag, Monte Carlo robustness, **ILP portfolio mode** (`scipy.milp`) |
| Data-centric ablation study | `evaluation/ablation.py` | Data decisions vs model family, paired-bootstrap 95% CIs |
| Provenance logs | `provenance.py` | Every drop has a reason code; `raw = kept + dropped` is asserted (`31,791,593` rows reconciled) |
| API + React & Streamlit apps | `api/main.py`, `frontend/`, `app/` | FastAPI + React/TypeScript/Vite SPA (Everyday Guide + ML Workbench) + Streamlit |

## Architecture

```mermaid
flowchart LR
  subgraph S[Official sources]
    PPD[HMLR Price Paid]
    CP[OS Code-Point Open]
    LK[ONS postcode lookup]
    IMD[IoD 2025]
    RENT[ONS PRMS + PIPR]
    EPC[(EPC - optional)]
  end
  subgraph P[Data pipeline]
    CL[cleaning.py]
    FE[features.py]
    EM[epc_match.py]
  end
  subgraph M[Models]
    IX[price_index.py]
    GB[L1 LightGBM rungs A-C]
    CF[normalized conformal.py rung D]
  end
  subgraph V[Service layer]
    SV[service.py]
    INV[invest/ rent, scorecard, optimizer]
  end
  S --> CL -->|1 clean_sales| FE
  EPC --> EM --> FE
  CL --> IX -->|3 area_index| FE
  FE -->|2 model_features| GB --> CF -->|4 predict interface| SV
  IX --> INV
  RENT --> INV -->|5 scorecard / optimizer| SV
  SV --> API[FastAPI :8000]
  API --> REACT[React + Vite SPA]
  SV --> APP[Streamlit app :8501]
```

Each numbered arrow is a written **data contract**. Details: [docs/architecture.md](docs/architecture.md),
[docs/project_overview.md](docs/project_overview.md), and [docs/models_overview.md](docs/models_overview.md).

## Quickstart

```bash
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
make install
```

**(a) Run live with the committed v2 artifacts (React SPA + FastAPI):**
```bash
cd frontend && pnpm install && pnpm build && cd ..
FAIRVALUE_ARTIFACTS=artifacts uvicorn fairvalue.api.main:app --host 127.0.0.1 --port 8000
# Open http://127.0.0.1:8000 (Web UI) and http://127.0.0.1:8000/docs (Swagger API)
```
For frontend hot-reload during development, run `uvicorn fairvalue.api.main:app --port 8000` in one terminal and `cd frontend && pnpm dev` in another (Vite proxies API routes to `:8000`).

**(b) Offline demo in about 2 minutes.** Uses a synthetic dataset written in the exact official file formats:
```bash
make demo        # synthetic data -> pipeline -> ablations (~30 s)
make demo-app    # open Streamlit on http://localhost:8501
```

**(c) Real data pipeline.** Needs about 6 GB to download (Price Paid 1995–2026 plus lookups); times are on a 4-core laptop:
```bash
make download    # HMLR 1995-2026, Code-Point, ONS lookup, IoD 2025, ONS rents, land values
make run         # clean -> features -> evaluate -> production model -> artifacts/ (~45-60 min)
make export      # (optional) refit the production model + artifacts only, reusing the saved evaluation
make ablate      # ablation study -> reports/ablation_report.md (~1.5-2 h)
make stress      # rate-shock stress test -> reports/stress_test.md
python scripts/generate_figures.py  # regenerate extended matplotlib/seaborn charts in reports/figures/
make app         # Streamlit web demo on the real artifacts (:8501)
make api         # REST API on :8000 (interactive docs at /docs)
```

**(d) Docker.** Serves the committed `artifacts/`:
```bash
docker compose up --build     # UI :8501, API :8000
```

**CLI.** `fairvalue download | synthetic | run | export | ablate | stress | benchmark | all [--config base|synthetic] [--set key=value ...]`.
Prepared data is cached per data configuration (`data/interim/prepared_<key>/`), so reruns and ablations resume
instead of starting from scratch.

## Results (v2 Final)

<!-- RESULTS -->
**Out-of-time test:** **130,792** category-A sales from **Aug 2025 to Jul 2026**, none of them seen in training or
calibration. Intervals are locally adaptive 80% and 90% normalized conformal bands.

| Model | MdAPE | Within ±10% | Within ±20% | 80% coverage | 90% coverage | 80% band width |
|---|---:|---:|---:|---:|---:|---:|
| Baseline: area median by type | 17.4% | 31.2% | 55.6% | 79.2% | 89.3% | 71% |
| Baseline: linear (ridge) | 11.8% | 43.6% | 71.1% | 79.0% | 89.3% | 44% |
| v1 Baseline (L2 + 34 feat + Mondrian) | 9.68% | 51.3% | 78.1% | 78.6% | 89.3% | 37.4% |
| **v2 Fair-value engine** (L1, 42 feat, rungs A–C, normalized conformal D) | **9.19%** | **53.2%** | **79.0%** | **77.9%** | **88.8%** | **34.8%** |

**How to read it:**
- **Accuracy.** The single-digit median error gate is beaten comfortably: **9.19% MdAPE** (down from 17.4% for the
  area-median baseline and 9.68% for v1). **53.2%** of unseen sales fall within ±10% of our point estimate.
- **Fairer, sharper bands.** Normalized conformal calibration cuts overall 80% width from `37.4%` to **`34.8%`** while
  lifting empirical 80% coverage on `>£2m` homes from **`37.0% → 61.7%`**, `£1m–2m` from **`65.9% → 76.9%`**, and
  Central London (`0–10 km`) from **`70.8% → 75.9%`** (full comparison: [`reports/before_after_comparison.md`](reports/before_after_comparison.md)).
- **Where it is hard.**
  - By property type, terraced homes are easiest (**7.8%**), while flats (**10.0%**) and detached houses (**11.6%**) are hardest.
  - A home's own sale history matters most: repeat sales score **8.2%** against **12.9%** for first sales.
  - Prime central London (Kensington & Chelsea **21.5%**, Westminster **18.9%**) and homes over £2m (**25.1%**) remain the weakest segments.

<!-- ABLATION_SUMMARY -->
**Do data decisions matter more than model choice?** Mostly, yes. Each row changes one thing and is scored on the
same `130,792`-sale test set (fast ablation settings; reference MdAPE **9.30%**). Full tables with 95% paired-bootstrap intervals:
[`reports/ablation_report.md`](reports/ablation_report.md).

| Change | Type | Effect on MdAPE (pp) |
|---|---|---:|
| Model: LightGBM → Area median | model | +8.05 |
| Repeat-sale features off (rung C) | data | +2.76 |
| LightGBM → Linear (ridge) | model | +2.53 |
| Local index adjustment off (rung B) | data | +1.04 |
| Sale history from 2010 instead of 1995 | data | +0.56 |
| LightGBM → HistGradientBoosting | model | +0.38 |
| Shorter training windows (3–10 years) | data | +0.07 to +0.14 |
| Neighbourhood IoD 2025 off | data | +0.09 |
| PPD category A + B | data | -0.07 |
| Raw instead of log target | data | +0.03 |
| Outlier rule (MAD vs hard limits vs none) | data | ≤ 0.01 |

Three data decisions (repeat-sale features, local index adjustment, and 1995+ sale-history depth) each move accuracy
**more than swapping to another tree family (`HistGradientBoosting`)**, and repeat-sale features move accuracy more
than replacing LightGBM with a linear model. **Stress test**: across the Oct 2022 – Sep 2023 rate shock (`n = 145,675`),
90% coverage held across every month (**88.7%** vs **88.9%** normal) while MdAPE moved from **9.3%** to **10.0%**
([`reports/stress_test.md`](reports/stress_test.md)).
<!-- /ABLATION_SUMMARY -->
<!-- /RESULTS -->

## Visual Analysis Gallery (Matplotlib & Seaborn)

| Figure | Focus |
|---|---|
| [`01_model_benchmark_and_error_cdf.png`](reports/figures/01_model_benchmark_and_error_cdf.png) | Baseline vs v2 headline metrics and cumulative error CDF (`n = 130,792`) |
| [`02_segment_accuracy_and_coverage.png`](reports/figures/02_segment_accuracy_and_coverage.png) | MdAPE and empirical 80%/90% coverage across property types, price bands, distance rings, tenure, and history |
| [`03_borough_performance.png`](reports/figures/03_borough_performance.png) | Best 10 vs worst 10 boroughs by MdAPE and conformal coverage |
| [`04_temporal_drift_and_stress_test.png`](reports/figures/04_temporal_drift_and_stress_test.png) | Monthly out-of-time stability (Aug 2025–Jul 2026) vs 2022–2023 rate-shock stress test |
| [`05_feature_importance_and_ladder.png`](reports/figures/05_feature_importance_and_ladder.png) | Top 15 production LightGBM split gains and Rung A→B→C→Tuned ladder progression |
| [`06_before_vs_after_comparison.png`](reports/figures/06_before_vs_after_comparison.png) | v1 Baseline vs v2 Final accuracy, hard-segment error reductions, and price-band coverage fairness |
| [`07_data_funnel_and_conformal_calibration.png`](reports/figures/07_data_funnel_and_conformal_calibration.png) | `31.79M` → `6.26M` provenance funnel, normalized Mondrian quantiles, and scale-booster drivers |
| [`08_ablation_ci_forest_and_window_scaling.png`](reports/figures/08_ablation_ci_forest_and_window_scaling.png) | Complete 95% paired-bootstrap CI forest plot and training-window accuracy vs runtime scaling |
| [`09_catchment_spatial_market_and_yield_frontier.png`](reports/figures/09_catchment_spatial_market_and_yield_frontier.png) | 50 km spatial price gradient and fair-price vs gross-yield frontier across 1,725 market cells |
| [`10_area_index_historical_trajectories.png`](reports/figures/10_area_index_historical_trajectories.png) | 30-year price index trajectories (1996–2026) and post-2010 inner vs outer borough divergence |
| [`11_borough_calibration_and_feature_families.png`](reports/figures/11_borough_calibration_and_feature_families.png) | All 79 boroughs accuracy vs coverage scatter and 42 features grouped by signal family |

Full reports: [`reports/evaluation.md`](reports/evaluation.md), [`reports/ablation_report.md`](reports/ablation_report.md),
[`reports/before_after_comparison.md`](reports/before_after_comparison.md), [`reports/stress_test.md`](reports/stress_test.md), and
[`reports/provenance.md`](reports/provenance.md). Deep-dive docs: [project overview](docs/project_overview.md),
[models overview](docs/models_overview.md), [data card](docs/data_card.md), and [model card](docs/model_card.md).

## Repository layout

```
configs/            base.yaml (real data, every decision), synthetic.yaml (offline demo)
src/fairvalue/
  data/             sources (readers + download), geo, postcodes, cleaning, contracts (runtime checks), epc_match, features, synthetic
  models/           price_index (rung B), estimators (baselines, L1 LightGBM), conformal (normalized rung D), fairvalue_model
  evaluation/       metrics, harness (segment tables), ablation (study + report)
  invest/           rent, scorecard, optimizer (ILP portfolio)
  api/              schemas (contracts 4 and 5), main (FastAPI + SPA mount + /ml/diagnostics)
  service.py        single entry point used by the API, React app, and Streamlit app
  pipeline.py       one-command pipeline + artifact export
  provenance.py     reason-coded drop log with balance check
  cli.py            `fairvalue` command
frontend/           React 19 + TypeScript + Vite + Tailwind + shadcn + Recharts + Leaflet SPA
app/                Streamlit web demo
scripts/            generate_figures.py (reproduces matplotlib/seaborn figures 07-11)
tests/              leakage, pipeline, EPC matching, conformal, index, invest, API
docs/               project_overview, models_overview, architecture, data_card, model_card, learning_guide, deployment, team_workflow
reports/            evaluation, ablation, stress test, provenance, before_after_comparison, figures/
artifacts/          trained v2 model + derived parquet tables served by the API and UIs
```

## Learn from this project

New to some of the ideas (conformal intervals, leakage, shrinkage, ILP)? Start with
[docs/learning_guide.md](docs/learning_guide.md). Each topic is a short *What / Why / Where in the code* note, and the
guide ends with exercises. To see how the six team workstreams map onto the code, read
[docs/team_workflow.md](docs/team_workflow.md).

## Limitations

- **No property size in this build.** EPC bulk data needs a personal sign-in, so floor area and energy rating are
  absent unless you add EPC files to `data/raw/epc/`. The matcher and the EPC ablations are ready for them.
- **No lease length** in open data. Short leases can cut a flat's value sharply.
- **Rents are area-level** (local authority) and not quality-adjusted. **Yields are gross**: no costs, voids, tax or
  financing.
- **Past growth is not a forecast.** Intervals are calibrated on recent data; a sudden market shock can break them.
- Hardest segments: flats, detached houses, first sales, homes over £1m and prime central London. Bands under-cover
  the price extremes (see the [model card](docs/model_card.md) segment tables).
- The optimizer ranks **areas and property profiles**, not listings. Open data contains no listings.

## Attribution

Contains HM Land Registry data © Crown copyright and database right 2026, licensed under the Open Government
Licence v3.0. Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail
copyright and database right 2026. Contains National Statistics data © Crown copyright and database right 2026.
English Indices of Deprivation 2025 (MHCLG, OGL v3.0). See [NOTICE.md](NOTICE.md).

Code: MIT ([LICENSE](LICENSE)).
