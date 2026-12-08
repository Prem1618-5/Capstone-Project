# Models & Quantitative Architecture (`fairvalue` v2)

This document explains every statistical, machine-learning, uncertainty-quantification, and optimization model used inside **`fairvalue`**, including the v1 → v2 modeling upgrades, feature engineering families, normalized conformal calibration, and TreeSHAP explainability.

---

## 1. The Four-Rung Modelling Ladder

`fairvalue` decomposes residential valuation into market trend, cross-sectional property quality, repeat-sale memory, and calibrated uncertainty instead of asking one model to extrapolate raw GBP prices across decades:

| Rung / Baseline | Formulation | Test MdAPE | Within ±10% | 80% Width | Role |
|---|---|---:|---:|---:|---|
| **Baseline 1: Area Median** | Trailing 24-month median by `(district, property_type)` with `(lad, type)` and `(type)` fallbacks | 17.36% | 31.2% | 70.8% | Naive spatial-type yardstick |
| **Baseline 2: Ridge Hedonic** | `Ridge(alpha=1.0)` with median imputation, missing indicators, standard scaling, and one-hot `property_type` / `lad` | 11.83% | 43.6% | 44.2% | Classical linear hedonic model |
| **Rung A** | LightGBM gradient-boosted trees directly on `log(price)` (ablation settings) | 12.42% | 42.1% | 49% | Non-linear tree baseline |
| **Rung B** | LightGBM on `log(price) - log_index` (re-adding `log_index` at inference) | 12.07% | 42.9% | 48% | Market-trend / quality separation |
| **Rung C** | Rung B + strictly past-only repeat-sale features (`prev_value`, `years_since_prev`, `index_change_since_prev`) | 9.30% | 52.8% | 36% | Property-specific memory |
| **v2 Tuned + Rung D** | **L1-objective LightGBM (42 features) + Normalized Split-Conformal Bands** | **9.19%** | **53.2%** | **34.8%** | **Production fair-value engine** |

![Model Benchmark and Error CDF](../reports/figures/01_model_benchmark_and_error_cdf.png)

---

## 2. Local Area Price Index (Rung B — `src/fairvalue/models/price_index.py`)

Tree ensembles cannot extrapolate beyond the target range seen during training. To keep predictions valid across market cycles and into the **2026-09** serving month, `build_area_index()` constructs a strictly past-only monthly price index for **83 local authorities (LADs) + 1 catchment-wide `ALL` fallback** across **4 property types** (`127,680` monthly index cells spanning **1995-01 to 2026-08**):

1. **Trailing window with registration lag:** For target month $m$, only transactions in $[m - \text{lag} - W, \; m - \text{lag} - 1]$ (`lag = 1` month, `W = 3` months) are visible.
2. **Empirical Bayes shrinkage ($K = 20$):** Thin `(LAD, property_type)` cells shrink smoothly toward a prior combining the LAD's overall median with its 24-month long-run type premium:
   $$\text{log\_index}_{a,t,m} = \frac{n_{a,t,m} \cdot \text{median}_{a,t,m} + K \cdot \text{prior}_{a,t,m}}{n_{a,t,m} + K}$$
3. **Zero-leakage guarantee:** Forward-fill only; no future prices ever enter historical index rows (`tests/test_leakage.py` corrupts future prices and asserts historical indices are bit-for-bit identical).

![30-Year Catchment Price Index Trajectories](../reports/figures/10_area_index_historical_trajectories.png)

---

## 3. Fair-Value Point Estimator (`src/fairvalue/models/estimators.py`)

### 3.1 v1 → v2 Model & Feature Upgrades

Between v1 (`9.68%` MdAPE) and v2 (`9.19%` MdAPE) on the identical **130,792** out-of-time test sales (Aug 2025 – Jul 2026), three targeted modeling improvements were introduced:

- **Median-Aligned Loss (`regression_l1`):** Replaced L2 (`regression`) with L1 (`regression_l1`), aligning tree leaf values directly with median absolute percentage error (`MdAPE`) rather than mean squared log error.
- **Anti-Overfitting Regularization:** Tightened leaf and L2 penalties in `configs/base.yaml` (`num_leaves: 255`, `min_data_in_leaf: 60`, `lambda_l2: 3.0`, `learning_rate: 0.05`, `feature_fraction: 0.8`, `bagging_fraction: 0.8`), using early stopping on `inner_valid` (3 months) followed by a `1.05 × best_iteration` refit on `train + inner_valid` (`2,647,857` production sales).
- **8 New Strictly Past-Only Features (34 → 42 total):**
  - **Type-specific local levels:** `postcode_type_level`, `postcode_type_n`, `sector_type_level`, `sector_type_n` (separating flats from terraced/detached homes on the same postcode/sector).
  - **Local momentum:** `sector_momentum` (12-month trailing sector level minus 24-month sector level).
  - **Address structure indicators:** `has_saon` (sub-unit/flat signal) and `paon_is_named` (named houses vs numbered street addresses).
  - **Holding-period market shift:** `index_change_since_prev` ($\text{log\_index}_m - \text{log\_index}_{\text{prev}}$).

### 3.2 All 42 Features Grouped by Signal Family

In the exported production LightGBM model ([`artifacts/model/lgbm_model.txt.gz`](../artifacts/model/lgbm_model.txt.gz)), split gain concentrates heavily in fine-grained type-specific pricing and repeat-sale history:

| Signal Family | Features | Share of Production Gain |
|---|---|---:|
| **v2 Type-Specific & Momentum (New)** | `postcode_type_level` (25.4%), `sector_type_level` (2.8%), `postcode_type_n` (1.8%), `sector_type_n` (1.5%), `sector_momentum` (1.5%) | **33.0%** |
| **Repeat-Sale History (Rung C)** | `prev_value` (15.1%), `index_change_since_prev` (4.6%), `years_since_prev` (3.0%), `has_prev`, `n_prev_sales` | **23.3%** |
| **Area Price Levels (v1 Core)** | `street_level` (6.2%), `postcode_level` (2.8%), `street_n` (1.5%), `sector_n` (1.4%), `postcode_n` (1.3%), `sector_level` (1.3%), `district_n` (1.3%), `district_level` (1.3%) | **17.1%** |
| **Neighbourhood Deprivation (IoD 2025)** | `imd_living_env` (1.4%), `imd_score`, `imd_income`, `imd_employment`, `imd_education`, `imd_health`, `imd_crime`, `imd_barriers` | **8.6%** |
| **Spatial Geometry** | `dist_km` (1.7%), `x_km`, `y_km`, `bearing`, `rot30_a`, `rot30_b`, `rot60_a`, `rot60_b` | **8.0%** |
| **Market Index & Time (Rung B)** | `month_index` (3.6%), `log_index` (2.5%), `calendar_month` | **6.9%** |
| **Property Attributes** | `property_type`, `is_leasehold`, `is_new_build`, `has_saon`, `paon_is_named` | **3.1%** |

![Feature Importance and Modelling Ladder](../reports/figures/05_feature_importance_and_ladder.png)
![Borough Calibration and Feature Families](../reports/figures/11_borough_calibration_and_feature_families.png)

---

## 4. Normalized Split-Conformal Uncertainty (`src/fairvalue/models/conformal.py`)

In v1, Mondrian conformal prediction used a **constant** log-scale half-width per `(property_type, has_prev)` group (`37.4%` median 80% width). That caused severe under-coverage in high-variance price extremes (`37.0%` coverage on `>£2m` homes) and over-coverage in predictable mid-market sales (`84.6%` on `£250k–500k`).

In **v2 (`method: "normalized"`)**, `ConformalCalibrator` fits a locally-adaptive two-stage uncertainty model on the 6-month calibration split (`55,798` rows in production; `79,434` rows in evaluation):

1. **5-Fold Cross-Fitted Residual-Scale Booster $\sigma(x)$:** A regularized shallow LightGBM regressor (`max_depth: 5`, `num_leaves: 31`, `lambda_l2: 5.0`, `180` trees) predicts $\log(|y_i - \hat{y}_i|)$ out-of-fold across **18 uncertainty features** (`pred_log_price`, `dist_km`, `x_km`, `y_km`, `property_type`, `is_leasehold`, `is_new_build`, `has_saon`, `paon_is_named`, `has_prev`, `years_since_prev`, `n_prev_sales`, `postcode_n`, `postcode_type_n`, `street_n`, `sector_n`, `sector_type_n`, `imd_score`).
2. **Normalized Mondrian Quantiles $q_g^{(\alpha)}$:** Inside each of the 8 `(property_type × has_prev)` groups, nonconformity scores are normalized by the predicted local difficulty:
   $$s_i = \frac{|y_i - \hat{y}_i|}{\sigma(x_i)}, \qquad \text{interval}_\alpha(x) = \exp\!\Big(\hat{y}(x) + \text{log\_index} \pm q_g^{(\alpha)} \cdot \sigma(x)\Big)$$

### What Drives Adaptive Uncertainty $\sigma(x)$?

From the exported scale booster inside [`artifacts/model/model_meta.json`](../artifacts/model/model_meta.json):
- **`years_since_prev` (`36.2%`):** Older prior sales carry higher idiosyncratic renovation/drift variance.
- **`pred_log_price` (`16.1%`):** Prime (`>£1m`) and entry-level (`<£250k`) tiers automatically receive wider intervals.
- **`dist_km` (`8.8%`):** Inner London (`0–10 km`) widens automatically relative to uniform outer commuter suburbs.
- **`property_type` (`7.7%`) & `n_prev_sales` (`5.8%`):** Flats and single-sale properties receive wider local scales.

### Fairness & Sharpness Impact (v1 → v2)

| Segment | v1 80% Coverage | v2 80% Coverage | v1 → v2 Width / MdAPE Gain |
|---|---:|---:|---|
| **Overall (`n = 130,792`)** | 78.6% | 77.9% | 80% width tightened **37.4% → 34.8%** (-2.58 pp) |
| **Price >£2m** | 37.0% | **61.7%** (+24.7 pp) | MdAPE **27.2% → 25.1%** (-2.09 pp) |
| **Price £1m–2m** | 65.9% | **76.9%** (+11.0 pp) | MdAPE **13.9% → 13.0%** (-0.98 pp) |
| **Central London (0–10 km)** | 70.8% | **75.9%** (+5.1 pp) | MdAPE **12.6% → 12.0%** (-0.66 pp) |
| **Price £250k–500k** | 84.6% | **79.5%** (right on 80%) | Width tightened **37% → 31%** |

![Data Funnel and Normalized Conformal Calibration](../reports/figures/07_data_funnel_and_conformal_calibration.png)
![Before vs After Comparison](../reports/figures/06_before_vs_after_comparison.png)

---

## 5. Per-Prediction Explainability & Investment Optimization

- **Exact TreeSHAP Explanations (`FairValueModel.explain`):** Uses LightGBM's native `pred_contrib=True` to compute per-feature Shapley contributions in log space and converts them to multiplicative percentage effects (`expm1(contrib) * 100`) alongside readable labels in `service.py`.
- **Multi-Criteria District Scorecard (`src/fairvalue/invest/scorecard.py`):** Combines district fair prices (`price_mid`, `lo80`, `hi80`), ONS PRMS/PIPR uplifted rents (`rent_lq`, `rent_median`, `rent_uq`), gross rental yields (`yield_low`, `yield_mid`, `yield_high`), 5-year annualized appreciation, index volatility, and IoD 2025 neighbourhood scores across **1,735** `(district × property_type)` cells.
- **Weight-Robust Ranking & ILP Portfolio Optimizer (`src/fairvalue/invest/optimizer.py`):** Ranks budget-feasible areas under user criterion weights (`appreciation`, `yield`, `neighbourhood`, `stability`), flags **Pareto-optimal** cells, measures **Monte Carlo robustness** across 200 random Dirichlet weight perturbations, and solves a **Mixed-Integer Linear Program (`scipy.optimize.milp`)** to select a diversified portfolio respecting `portfolio_budget`, `portfolio_size`, and `max_per_lad` constraints.
