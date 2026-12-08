# Before vs. After Model Comparison (Full UK Real Dataset)

Evaluated on the identical out-of-time test set (**130,792 sales**, Aug 2025 – Jul 2026) and rate-shock stress test (Oct 2022 – Sep 2023, **145,675 sales**).

## 1. Headline Benchmark Comparison

| Metric | v1 Baseline (L2 + 34 feat + Mondrian) | v2 Final (L1 + 42 feat + Norm. Conformal) | Change |
|---|---:|---:|---:|
| **Test MdAPE** (lower better) | 9.68% | **9.19%** | **-0.49 pp** |
| **Within ±10%** (higher better) | 51.26% | **53.24%** | **+1.98 pp** |
| **Within ±20%** (higher better) | 78.05% | **79.02%** | **+0.97 pp** |
| **MAPE** | 15.03% | **14.77%** | **-0.26 pp** |
| **80% Interval Coverage** | 78.57% | 77.93% | -0.64 pp |
| **80% Interval Width** (sharper better) | 37.4% | **34.8%** | **-2.58 pp** |
| **90% Interval Coverage** | 89.25% | 88.83% | -0.43 pp |
| **90% Interval Width** (sharper better) | 53.1% | **48.6%** | **-4.59 pp** |
| **Rate-Shock MdAPE (2022–2023)** | 10.74% | **10.04%** | **-0.70 pp** |
| **Rate-Shock Within ±10%** | 47.26% | **49.84%** | **+2.59 pp** |

## 2. Hard-Segment Error & Coverage Fairness Gains

| Segment | v1 MdAPE | v2 MdAPE | ΔMdAPE | v1 Cov 80 | v2 Cov 80 |
|---|---:|---:|---:|---:|---:|
| Flat/maisonette | 10.9% | **10.0%** | -0.85 pp | 77.8% | **76.7%** |
| Detached | 12.2% | **11.6%** | -0.67 pp | 78.0% | **78.8%** |
| Terraced | 8.0% | **7.8%** | -0.19 pp | 79.5% | **78.6%** |
| Sold before | 8.6% | **8.2%** | -0.42 pp | 78.8% | **77.6%** |
| First sale in data | 13.6% | **12.9%** | -0.71 pp | 77.8% | **78.7%** |
| Central London (0–10 km) | 12.6% | **12.0%** | -0.66 pp | 70.8% | **75.9%** |
| New build | 16.4% | **15.5%** | -0.85 pp | 82.1% | **80.4%** |
| Price £250k–500k | 8.1% | **7.9%** | -0.27 pp | 84.6% | **79.5%** |
| Price £1m–2m | 13.9% | **13.0%** | -0.98 pp | 65.9% | **76.9%** |
| Price >£2m | 27.2% | **25.1%** | -2.09 pp | 37.0% | **61.7%** |

## 3. What Changed (Anti-Overfitting & Engineering)

- **Past-only features (42 total, up from 34):** Added `postcode_type_level/n`, `sector_type_level/n`, `sector_momentum`, `has_saon`, `paon_is_named`, and `index_change_since_prev` — all strictly past-only (`as_of_lag_months = 1`) and verified bit-for-bit by `tests/test_leakage.py`.
- **Objective & regularization:** Switched LightGBM from L2 (`regression`) to median-aligned `regression_l1` with stronger leaf regularization (`min_data_in_leaf: 60`, `lambda_l2: 3.0`), validated on `inner_valid` + `calib` before final test scoring.
- **Normalized conformal calibration:** Replaced constant per-group half-widths with 5-fold cross-fitted residual-scale normalization on `calib`, raising `>£2m` 80% coverage from **37.0% → 61.7%**, `£1m–2m` from **65.9% → 76.9%**, and Central London (`0–10 km`) from **70.8% → 75.9%**, while tightening `£250k–500k` width from **37% → 31%**.
- **Memory & speed:** Downcast numeric features to `float32`/`int32`, parallelized PPD loading (`4` threads), vectorized `build_area_index` & `paired_bootstrap_mdape`, and fixed Windows UTF-8 report encoding.

![Before vs After Comparison](figures/06_before_vs_after_comparison.png)
