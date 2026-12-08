# Ablation report: do data decisions matter more than model choice?

Every row changes exactly one decision relative to the reference configuration and is scored on the same out-of-time test set (2025-08-01 to 2026-07-31, 130,792 sales). For speed, all variants use learning rate 0.1 and no refit, so absolute numbers are slightly worse than the final model; the *differences* are what matter.

Reference MdAPE: **9.30%**, within ±10%: 52.8%, 80% coverage: 78.3%, 90% coverage: 88.9%.

ΔMdAPE is in percentage points (pp); negative = better than the reference. The 95% interval comes from a paired bootstrap over test sales.

## 1. PPD category

*The cost or benefit of strict cleaning.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Category A only (reference) | 2,458,213 | 9.30% | +0.00 | [+0.00, +0.00] | 52.8% | 78.8% | 78.3% | 88.9% | 36% |
| Category A + B | 2,680,683 | 9.23% | -0.07 | [-0.12, -0.03] | 53.1% | 79.1% | 78.4% | 89.0% | 35% |

## 2. Outlier rule

*How sensitive results are to trimming.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Hard limits + robust MAD (reference) | 2,458,213 | 9.30% | +0.00 | [+0.00, +0.00] | 52.8% | 78.8% | 78.3% | 88.9% | 36% |
| Hard limits only | 2,489,413 | 9.30% | -0.00 | [-0.05, +0.04] | 52.7% | 78.9% | 78.2% | 88.9% | 35% |
| No outlier rule | 2,489,621 | 9.32% | +0.01 | [-0.03, +0.05] | 52.8% | 78.8% | 78.1% | 89.0% | 35% |

## 3. EPC enrichment

*The value of floor area and energy data.*

> Not run: EPC bulk data is not available in this build (it needs a free personal sign-in). Run with EPC files in data/raw/epc/ to measure this effect.

## 4. Address matching

*The trade between match precision and coverage.*

> Not run: EPC bulk data is not available in this build (it needs a free personal sign-in). Run with EPC files in data/raw/epc/ to measure this effect.

Matcher check on a **simulated** golden sample (20,000 real sale addresses rewritten the way EPC assessors write them, plus a decoy neighbouring flat for each):

| Method | Precision | Recall | Flat precision | Flat recall |
|---|---:|---:|---:|---:|
| strict | 100.0% | 85.8% | 99.9% | 85.6% |
| fuzzy | 100.0% | 100.0% | 99.9% | 99.9% |

## 5. Neighbourhood features

*Whether deprivation data adds signal.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| IoD 2025 on (reference) | 2,458,213 | 9.30% | +0.00 | [+0.00, +0.00] | 52.8% | 78.8% | 78.3% | 88.9% | 36% |
| IoD 2025 off | 2,458,213 | 9.39% | +0.09 | [+0.05, +0.13] | 52.5% | 78.5% | 78.2% | 89.0% | 36% |

## 6. Training window

*How far back relevant history reaches.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Since 2010, ~15 years (reference) | 2,458,213 | 9.30% | +0.00 | [+0.00, +0.00] | 52.8% | 78.8% | 78.3% | 88.9% | 36% |
| Since 1995, ~30 years | 5,987,629 | 9.28% | -0.02 | [-0.07, +0.03] | 52.9% | 78.8% | 78.2% | 89.1% | 35% |
| 10 years | 1,602,437 | 9.37% | +0.07 | [+0.02, +0.10] | 52.6% | 78.7% | 78.0% | 88.9% | 35% |
| 5 years | 758,373 | 9.41% | +0.10 | [+0.06, +0.15] | 52.3% | 78.5% | 77.9% | 88.9% | 35% |
| 3 years | 412,348 | 9.44% | +0.14 | [+0.10, +0.18] | 52.2% | 78.3% | 78.2% | 89.1% | 36% |

## 7. Index adjustment (rung B)

*The effect of modelling relative to the market.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Index on (reference) | 2,458,213 | 9.30% | +0.00 | [+0.00, +0.00] | 52.8% | 78.8% | 78.3% | 88.9% | 36% |
| Index off | 2,458,213 | 10.34% | +1.04 | [+0.98, +1.12] | 48.7% | 75.5% | 76.2% | 87.9% | 37% |

## 8. Target transform

*Whether the log transform helps.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Log target (reference) | 2,458,213 | 9.30% | +0.00 | [+0.00, +0.00] | 52.8% | 78.8% | 78.3% | 88.9% | 36% |
| Raw target | 2,458,213 | 9.33% | +0.03 | [-0.01, +0.07] | 52.6% | 78.6% | 78.7% | 89.6% | 35% |

## 9. Edge effect

*Whether boundary sales help or hurt (both rows use 2010+ history so the 70 km variant fits in 15 GB of memory; the effect is the difference between the two rows).*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Train inside 50 km, history from 2010 | 2,438,027 | 9.86% | +0.56 | [+0.50, +0.62] | 50.5% | 76.6% | 78.2% | 89.2% | 38% |
| Train on 70 km ring, history from 2010 | 3,100,296 | 9.86% | +0.56 | [+0.50, +0.61] | 50.6% | 76.5% | 78.3% | 89.2% | 38% |

## H. Sale-history depth

*Whether pre-2010 sales help as history (index and repeat sales).*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| History from 1995 (reference) | 2,458,213 | 9.30% | +0.00 | [+0.00, +0.00] | 52.8% | 78.8% | 78.3% | 88.9% | 36% |
| History from 2010 only | 2,438,027 | 9.86% | +0.56 | [+0.50, +0.62] | 50.5% | 76.6% | 78.2% | 89.2% | 38% |

## C. Repeat-sale features (rung C)

*How much a property's own sale history adds.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Repeat-sale on (reference) | 2,458,213 | 9.30% | +0.00 | [+0.00, +0.00] | 52.8% | 78.8% | 78.3% | 88.9% | 36% |
| Repeat-sale off | 2,458,213 | 12.07% | +2.76 | [+2.69, +2.85] | 42.9% | 70.3% | 79.4% | 89.7% | 48% |

## M. Model family

*Effect of changing the algorithm, data held fixed.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| LightGBM (reference) | 2,458,213 | 9.30% | +0.00 | [+0.00, +0.00] | 52.8% | 78.8% | 78.3% | 88.9% | 36% |
| HistGradientBoosting | 2,458,213 | 9.69% | +0.38 | [+0.33, +0.44] | 51.3% | 77.9% | 78.4% | 89.1% | 36% |
| Linear (ridge) | 2,458,213 | 11.83% | +2.53 | [+2.46, +2.62] | 43.6% | 71.1% | 79.0% | 89.3% | 44% |
| Area median | 2,458,213 | 17.36% | +8.05 | [+7.92, +8.16] | 31.2% | 55.6% | 79.2% | 89.3% | 71% |

## L. Modelling ladder

*What each committed rung adds.*

| Variant | Train rows | MdAPE | ΔMdAPE (pp) | 95% CI (pp) | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---:|
| Rung A: trees on log price | 2,458,213 | 12.42% | +3.12 | [+3.04, +3.18] | 42.1% | 69.2% | 79.3% | 89.5% | 49% |
| Rung B: + local index target | 2,458,213 | 12.07% | +2.76 | [+2.69, +2.85] | 42.9% | 70.3% | 79.4% | 89.7% | 48% |
| Rung C: + repeat-sale features (reference) | 2,458,213 | 9.30% | +0.00 | [+0.00, +0.00] | 52.8% | 78.8% | 78.3% | 88.9% | 36% |

## Summary: size of each effect

Largest |ΔMdAPE| among each data decision's alternatives, next to each model swap:

| Change | Type | Largest |ΔMdAPE| (pp) |
|---|---|---:|
| Model: LightGBM -> Area median | model swap | 8.05 |
| Repeat-sale features (rung C) | data decision | 2.76 |
| Model: LightGBM -> Linear (ridge) | model swap | 2.53 |
| Index adjustment (rung B) | data decision | 1.04 |
| Sale-history depth | data decision | 0.56 |
| Model: LightGBM -> HistGradientBoosting | model swap | 0.38 |
| Training window | data decision | 0.14 |
| Neighbourhood features | data decision | 0.09 |
| PPD category | data decision | 0.07 |
| Target transform | data decision | 0.03 |
| Outlier rule | data decision | 0.01 |
| Edge effect | data decision | 0.00 |

- Data decisions with a larger effect than **Area median** (8.05 pp): **none**.
- Data decisions with a larger effect than **Linear (ridge)** (2.53 pp): **Repeat-sale features (rung C)**.
- Data decisions with a larger effect than **HistGradientBoosting** (0.38 pp): **Repeat-sale features (rung C), Index adjustment (rung B), Sale-history depth**.

Reading: a swap to another tree ensemble is the fair comparison for 'model choice'; the linear model and the area median show how much any flexible learner adds.

![Effect sizes](ablation_effects.png)

