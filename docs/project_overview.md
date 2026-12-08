# Project Overview: `fairvalue` Real Estate Valuation & Investment Optimization

**`fairvalue`** is an end-to-end, reproducible, data-centric AI system for residential property price estimation, gross rental yield analysis, and budget-constrained investment optimization within **50 km of Charing Cross, London**.

Built exclusively from official UK open registries (**HM Land Registry Price Paid Data**, **OS Code-Point Open**, **ONS Postcode Lookup**, **MHCLG English Indices of Deprivation 2025**, **ONS Private Rental Market Statistics**, and **ONS Price Index of Private Rents**), the project answers both a practical consumer question (*"What is a fair price band, area rent range, and gross yield here?"*) and a scientific research question (*"Do data decisions move valuation accuracy more than model choice?"*).

---

## 1. UN SDG Alignment

| SDG | How `fairvalue` Contributes |
|---|---|
| **SDG 8 — Decent Work & Economic Growth** | Free, transparent fair-price bands and yield ranges empower first-time buyers, renters, and small landlords with the same analytical clarity typically locked behind paid proptech portals. |
| **SDG 9 — Industry, Innovation & Infrastructure** | Open, contract-driven, provenance-audited ML pipeline (`31.79M` raw records reconciled with SHA-256 checksums and zero-leakage guarantees). |
| **SDG 11 — Sustainable Cities & Communities** | Catchment-wide comparison across **79 local authorities** and **1,735 district-type cells**, exposing affordability, rental yield, growth, volatility, and IoD 2025 deprivation side-by-side. |

---

## 2. End-to-End System Architecture

The codebase separates data ingestion, feature generation, modeling, investment analytics, API serving, and frontend interfaces behind **five explicit data contracts** (detailed in [architecture.md](architecture.md)):

```
Official UK Sources (6+ GB raw)
   │
   ▼  src/fairvalue/data/ (cleaning.py, geo.py, features.py, epc_match.py)
   ├─ Contract 1: clean_sales  (31,791,593 raw -> 6,256,373 clean kept inside 50 km)
   ├─ Contract 2: model_features (42 strictly past-only features, as_of_lag_months = 1)
   │
   ▼  src/fairvalue/models/ (price_index.py, estimators.py, conformal.py)
   ├─ Contract 3: area_index (127,680 monthly LAD x type rows, 1995-01 to 2026-08)
   ├─ Contract 4: FairValueModel (L1 LightGBM + 5-fold Normalized Conformal Bands + TreeSHAP)
   │
   ▼  src/fairvalue/invest/ + service.py (rent.py, scorecard.py, optimizer.py)
   ├─ Contract 5: Scorecard (1,735 district-type cells) + MILP Portfolio Optimizer
   │
   ▼  Serving & Presentation
   ├─ FastAPI REST API (src/fairvalue/api/main.py -> :8000, Swagger /docs)
   ├─ React + TypeScript + Vite Web Application (frontend/ -> mounted at / by FastAPI)
   └─ Streamlit Web App (app/streamlit_app.py -> :8501)
```

### 2.1 Data Provenance & Leakage Control

- **Full-history reconciliation:** `31,791,593` HMLR rows (1995–2026) are audited into `6,256,373` kept catchment sales and `25,535,220` dropped rows with explicit reason codes (`raw = kept + dropped` asserted at runtime).
- **Long history, recent training:** History from **1995** feeds the local price index and repeat-sale features (raising repeat-sale coverage on test sales to **72.5%**), while training rows start in **2010** (`2,647,857` production rows) so the model learns post-2010 market relationships without wasting 2.4x compute.
- **Zero-leakage test harness:** `tests/test_leakage.py` corrupts future prices after a cutoff date and verifies all earlier area indices and features remain unchanged.

![Data Provenance Funnel and Conformal Calibration](../reports/figures/07_data_funnel_and_conformal_calibration.png)

---

## 3. Dual-Mode Web Platform & REST API

### 3.1 React + TypeScript + Vite Web App (`frontend/`)
Located in [`frontend/`](../frontend), built with **React 19**, **TypeScript**, **Vite**, **Tailwind CSS v4**, **shadcn / Base UI**, **Recharts**, **Leaflet / React-Leaflet**, and **Motion**, and served directly by FastAPI when built (`frontend/dist`):

- **Everyday Guide Mode** (consumer-friendly language & visual guides):
  - **Home Price:** Fair price band (`lo90`–`hi90` and `lo80`–`hi80`), asking-price quote check, comparable local sales, and plain-English value drivers.
  - **Rent & Return:** Area rent quartiles (by bedrooms and property type) and gross yield ranges.
  - **Area Finder:** Budget-constrained area shortlisting with custom priority sliders, map pins, and Pareto highlights.
  - **Neighbourhoods:** Local IoD 2025 deprivation and district stability explorer.
  - **How It Works:** Transparent methodology and limitations guide.
- **ML Workbench Mode** (technical diagnostics & telemetry):
  - **Fair Price & SHAP:** Interactive `POST /predict` workbench with raw TreeSHAP driver bars and JSON contract inspector.
  - **Rent & Yield:** LAD-level PRMS/PIPR rent & scorecard inspector.
  - **Optimizer & MILP:** Full multi-criteria optimizer with Monte Carlo robustness and `scipy.milp` portfolio construction.
  - **Area Index:** Monthly time-series explorer (`1995–2026`) by LAD and property type.
  - **ML Benchmarks & Ablations:** Live dashboard powered by `/ml/diagnostics` showing v1 vs v2 benchmarks, segment coverage tables, all 11 ablation experiments with 95% CIs, rate-shock stress tests, feature importances, and provenance logs.
  - **System & Contracts:** Live `/health` latency probe, artifact metadata, and schema contract inspection.

### 3.2 FastAPI Service (`src/fairvalue/api/main.py`)
Exposes `/health`, `/info`, `/predict`, `/rent`, `/scorecard`, `/optimize`, `/index`, `/areas`, `/locations/search`, and `/ml/diagnostics`, plus mounts `frontend/dist` at `/` when compiled.

### 3.3 Streamlit App (`app/streamlit_app.py`)
Provides an alternative standalone Python UI (`make app` / `docker compose up`) backed by the exact same `FairValueService` layer.

---

## 4. Key Experimental Results & Analysis

### 4.1 Out-of-Time Evaluation (`n = 130,792` sales, Aug 2025 – Jul 2026)

| Metric | Area Median | Linear Ridge | v1 Baseline (L2 + Mondrian) | **v2 Final (L1 + 42 feat + Norm. Conformal)** |
|---|---:|---:|---:|---:|
| **MdAPE** | 17.4% | 11.8% | 9.68% | **9.19%** |
| **Within ±10%** | 31.2% | 43.6% | 51.26% | **53.24%** |
| **Within ±20%** | 55.6% | 71.1% | 78.05% | **79.02%** |
| **80% Coverage / Width** | 79.2% / 70.8% | 79.0% / 44.2% | 78.6% / 37.4% | **77.9% / 34.8%** |
| **90% Coverage / Width** | 89.3% / 96.4% | 89.3% / 59.8% | 89.3% / 53.1% | **88.8% / 48.6%** |

### 4.2 Nine-Part Data-Centric Ablation Study

Evaluated on the same `130,792` unseen test sales (fast ablation reference MdAPE `9.30%`, 95% paired-bootstrap CIs):
- **Repeat-sale features (Rung C)** are the single largest design lever (`+2.76 pp` MdAPE when removed, `[+2.69, +2.85]`), outranking swapping LightGBM for Linear Ridge (`+2.53 pp`) or HistGradientBoosting (`+0.38 pp`).
- **Local price index (Rung B)** cuts MdAPE by `1.04 pp` (`[+0.98, +1.12]`) and prevents temporal drift.
- **1995+ sale-history depth** cuts MdAPE by `0.56 pp` (`[+0.50, +0.62]`) compared to 2010-only history—more than swapping tree families (`+0.38 pp`)—while keeping training rows at 2010+ achieves virtually identical accuracy (`9.30%` vs `9.28%` for 1995+ training) in **2.4× less time** (`222s` vs `534s`).
- **Category A+B (`-0.07 pp`), IoD 2025 (`+0.09 pp`), log target (`+0.03 pp`), MAD outliers (`±0.01 pp`), and 70 km training ring (`0.00 pp`)** show modest or negligible effects once strong location levels and repeat-sale features are present.

![Ablation Forest Plot and Training Window Scaling](../reports/figures/08_ablation_ci_forest_and_window_scaling.png)

### 4.3 Rate-Shock Stress Test & Spatial Market Dynamics

- **2022–2023 Rate-Shock Stress Test (`n = 145,675` sales, Oct 2022 – Sep 2023):** Through the steepest UK mortgage rate spike in decades, empirical coverage stayed rock-solid across all 12 months (**78.1% / 88.7%**, vs **78.3% / 88.9%** in 2025–2026) while MdAPE rose modestly from `9.3%` to `10.0%`.
- **Spatial & Yield Structure:** Across **1,735** district-type cells (median price **£521k**, median gross yield **4.22%**), inner boroughs (`0–10 km`, e.g., Kensington & Chelsea `21.5%` MdAPE, Westminster `18.9%`) exhibit the highest heterogeneity and lowest yields (`2–3%`), whereas outer commuter-belt towns (`20–50 km`, e.g., Crawley `6.4%`, Harlow `6.7%`, Thurrock `7.0%`) achieve sub-7.5% errors and `5–7%+` gross yields.

![Segment Accuracy and Coverage](../reports/figures/02_segment_accuracy_and_coverage.png)
![Borough Performance](../reports/figures/03_borough_performance.png)
![Temporal Drift and Rate-Shock Stress Test](../reports/figures/04_temporal_drift_and_stress_test.png)
![Catchment Spatial Map and Gross Yield Frontier](../reports/figures/09_catchment_spatial_market_and_yield_frontier.png)

---

## 5. Related Documentation

- [docs/models_overview.md](models_overview.md) — Detailed mathematical & engineering breakdown of all models.
- [docs/model_card.md](model_card.md) — Formal model card, segment fairness tables, strong-tier gates, and ethical caveats.
- [docs/data_card.md](data_card.md) — Official UK sources, cleaning rules, and provenance log.
- [docs/architecture.md](architecture.md) — The five data contracts and leakage controls.
- [reports/before_after_comparison.md](../reports/before_after_comparison.md) — Direct v1 vs v2 benchmark comparison.
- [reports/evaluation.md](../reports/evaluation.md) — Full 79-borough and segment evaluation tables.
- [reports/ablation_report.md](../reports/ablation_report.md) — Full ablation report with 95% bootstrap confidence intervals.
