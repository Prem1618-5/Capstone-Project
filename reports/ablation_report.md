# Ablation report: do data decisions matter more than model choice?

Every row changes exactly one decision relative to the reference configuration and is scored on the same out-of-time test set (2025-08-01 to 2026-07-31, 120,103 sales). For speed, all variants use learning rate 0.1 and no refit, so absolute numbers are slightly worse than the final model; the *differences* are what matter.

Reference MdAPE: **9.61%**, within ±10%: 51.5%, 80% coverage: 78.9%, 90% coverage: 89.5%.

ΔMdAPE is in percentage points (pp); negative = better than the reference. The 95% interval comes from a paired bootstrap over test sales.

## 1. PPD category

*The cost or benefit of strict cleaning.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Category A only (reference) | 2,461,584 | 9.61% | +0.00 | [+0.00, +0.00] | 51.5% | 78.8% | 78.9% | 89.5% | 39% |
| Category A + B | 2,684,811 | 9.62% | +0.01 | [-0.03, +0.06] | 51.4% | 78.9% | 79.2% | 89.7% | 40% |

## 2. Outlier rule

*How sensitive results are to trimming.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Hard limits + robust MAD (reference) | 2,461,584 | 9.61% | +0.00 | [+0.00, +0.00] | 51.5% | 78.8% | 78.9% | 89.5% | 39% |
| Hard limits only | 2,489,183 | 9.55% | -0.06 | [-0.10, -0.00] | 51.7% | 79.0% | 78.9% | 89.4% | 39% |
| No outlier rule | 2,489,391 | 9.57% | -0.04 | [-0.09, +0.01] | 51.7% | 78.9% | 79.0% | 89.5% | 39% |

## 3. EPC enrichment

*The value of floor area and energy data.*

> Not run: EPC bulk data is not available in this build (it needs a free personal sign-in). Run with EPC files in data/raw/epc/ to measure this effect.

## 4. Address matching

*The trade between match precision and coverage.*

> Not run: EPC bulk data is not available in this build (it needs a free personal sign-in). Run with EPC files in data/raw/epc/ to measure this effect.

Matcher check on a **simulated** golden sample (20,000 real sale addresses rewritten the way EPC assessors write them, plus a decoy neighbouring flat for each):

| Method | Precision | Recall | Flat precision | Flat recall |
|---|---:|---:|---:|---:|
| strict | 99.9% | 92.7% | 99.8% | 87.2% |
| fuzzy | 99.9% | 98.6% | 99.8% | 98.3% |

## 5. Neighbourhood features

*Whether deprivation data adds signal.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| IoD 2025 on (reference) | 2,461,584 | 9.61% | +0.00 | [+0.00, +0.00] | 51.5% | 78.8% | 78.9% | 89.5% | 39% |
| IoD 2025 off | 2,461,584 | 9.64% | +0.03 | [-0.01, +0.08] | 51.4% | 78.6% | 79.0% | 89.4% | 39% |

## 6. Training window

*How far back relevant history reaches.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Since 2010, ~15 years (reference) | 2,461,584 | 9.61% | +0.00 | [+0.00, +0.00] | 51.5% | 78.8% | 78.9% | 89.5% | 39% |
| Since 1995, ~30 years | 5,990,924 | 9.55% | -0.06 | [-0.10, -0.01] | 51.8% | 79.1% | 79.0% | 89.4% | 39% |
| 10 years | 1,605,205 | 9.60% | -0.01 | [-0.05, +0.04] | 51.6% | 78.8% | 78.9% | 89.5% | 39% |
| 5 years | 759,556 | 9.73% | +0.12 | [+0.08, +0.17] | 51.1% | 78.4% | 78.8% | 89.5% | 39% |
| 3 years | 413,034 | 9.78% | +0.17 | [+0.12, +0.21] | 50.9% | 78.3% | 78.9% | 89.6% | 40% |

## 7. Index adjustment (rung B)

*The effect of modelling relative to the market.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Index on (reference) | 2,461,584 | 9.61% | +0.00 | [+0.00, +0.00] | 51.5% | 78.8% | 78.9% | 89.5% | 39% |
| Index off | 2,461,584 | 10.57% | +0.96 | [+0.87, +1.04] | 48.0% | 75.0% | 76.4% | 87.7% | 39% |

## 8. Target transform

*Whether the log transform helps.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Log target (reference) | 2,461,584 | 9.61% | +0.00 | [+0.00, +0.00] | 51.5% | 78.8% | 78.9% | 89.5% | 39% |
| Raw target | 2,461,584 | 9.79% | +0.18 | [+0.13, +0.23] | 50.8% | 78.1% | 79.5% | 89.9% | 40% |

## 9. Edge effect

*Whether boundary sales help or hurt (both rows use 2010+ history so the 70 km variant fits in 15 GB of memory; the effect is the difference between the two rows).*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Train inside 50 km, history from 2010 | 2,440,980 | 10.27% | +0.66 | [+0.61, +0.72] | 49.0% | 76.2% | 79.1% | 89.7% | 43% |
| Train on 70 km ring, history from 2010 | 3,104,257 | 10.26% | +0.65 | [+0.60, +0.72] | 49.0% | 76.1% | 79.0% | 89.5% | 43% |

## H. Sale-history depth

*Whether pre-2010 sales help as history (index and repeat sales).*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| History from 1995 (reference) | 2,461,584 | 9.61% | +0.00 | [+0.00, +0.00] | 51.5% | 78.8% | 78.9% | 89.5% | 39% |
| History from 2010 only | 2,440,980 | 10.27% | +0.66 | [+0.61, +0.72] | 49.0% | 76.2% | 79.1% | 89.7% | 43% |

## C. Repeat-sale features (rung C)

*How much a property's own sale history adds.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Repeat-sale on (reference) | 2,461,584 | 9.61% | +0.00 | [+0.00, +0.00] | 51.5% | 78.8% | 78.9% | 89.5% | 39% |
| Repeat-sale off | 2,461,584 | 12.70% | +3.09 | [+2.99, +3.19] | 40.9% | 68.9% | 79.6% | 89.9% | 47% |

## M. Model family

*Effect of changing the algorithm, data held fixed.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| LightGBM (reference) | 2,461,584 | 9.61% | +0.00 | [+0.00, +0.00] | 51.5% | 78.8% | 78.9% | 89.5% | 39% |
| HistGradientBoosting | 2,461,584 | 9.80% | +0.19 | [+0.13, +0.24] | 50.8% | 78.1% | 79.0% | 89.4% | 40% |
| Linear (ridge) | 2,461,584 | 11.82% | +2.21 | [+2.13, +2.30] | 43.6% | 71.6% | 79.1% | 89.6% | 50% |
| Area median | 2,461,584 | 17.18% | +7.57 | [+7.43, +7.69] | 31.5% | 56.1% | 79.8% | 89.9% | 66% |

## L. Modelling ladder

*What each committed rung adds.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Rung A: trees on log price | 2,461,584 | 13.11% | +3.50 | [+3.38, +3.60] | 39.8% | 67.6% | 79.7% | 89.7% | 47% |
| Rung B: + local index target | 2,461,584 | 12.70% | +3.09 | [+2.99, +3.19] | 40.9% | 68.9% | 79.6% | 89.9% | 47% |
| Rung C: + repeat-sale features (reference) | 2,461,584 | 9.61% | +0.00 | [+0.00, +0.00] | 51.5% | 78.8% | 78.9% | 89.5% | 39% |

## Summary: size of each effect

Largest |ΔMdAPE| among each data decision's alternatives, next to each model swap:

| Change | Type | Largest |ΔMdAPE| (pp) |
|---|---|---:|
| Model: LightGBM -> Area median | model swap | 7.57 |
| Repeat-sale features (rung C) | data decision | 3.09 |
| Model: LightGBM -> Linear (ridge) | model swap | 2.21 |
| Index adjustment (rung B) | data decision | 0.96 |
| Sale-history depth | data decision | 0.66 |
| Model: LightGBM -> HistGradientBoosting | model swap | 0.19 |
| Target transform | data decision | 0.18 |
| Training window | data decision | 0.17 |
| Outlier rule | data decision | 0.06 |
| Neighbourhood features | data decision | 0.03 |
| PPD category | data decision | 0.01 |
| Edge effect | data decision | 0.01 |

- Data decisions with a larger effect than **Area median** (7.57 pp): **none**.
- Data decisions with a larger effect than **Linear (ridge)** (2.21 pp): **Repeat-sale features (rung C)**.
- Data decisions with a larger effect than **HistGradientBoosting** (0.19 pp): **Repeat-sale features (rung C), Index adjustment (rung B), Sale-history depth**.

Reading: a swap to another tree ensemble is the fair comparison for 'model choice'; the linear model and the area median show how much any flexible learner adds.

![Effect sizes](ablation_effects.png)

