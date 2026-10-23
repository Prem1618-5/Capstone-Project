# Model card: fair-value engine

## Intended use

- **For:** people in the 50 km London catchment who are thinking about buying, renting or investing, and who want
  a *fair price band* for a property profile (postcode, type, tenure, new-build, optional previous sale). The band is
  a reference point for negotiation and a check on asking prices, plus input to an area-level investment scorecard.
- **Not for:** mortgage lending, formal valuation (RICS Red Book), tax, legal or insurance decisions, automated
  decisions about individuals, or areas outside the catchment. It gives **information, not financial advice**.

## Model ladder

| Rung | What | Why |
|---|---|---|
| Baseline 1 | Median price of the same postcode district × type over the last two training years | The naive yardstick to beat |
| Baseline 2 | Ridge regression on the same features (one-hot type and borough) | The classic hedonic approach |
| **A** | LightGBM gradient-boosted trees on **log price** | Strong default for mixed tabular data; the log tames skew |
| **B** | Target = log price − **local price index** (LAD × type, past-only); add it back at prediction | Separates market movement from property differences |
| **C** | **Repeat-sale** features: previous price (index-adjusted), years since, sale count | Strong signal for the ~half of homes that sold before |
| **D** | **Mondrian split-conformal** intervals by property type, 80% and 90% | Bands whose real coverage we can check |

**LightGBM settings** (`configs/base.yaml: model.lgbm`):
- learning rate 0.05, 255 leaves, ≥40 rows per leaf;
- 80% feature and row subsampling, L2 regularisation 1.0;
- early stopping (L1 metric) on the last 3 training months;
- then a refit on train + those months for 1.05 × the best number of rounds.

## Features

`data/features.py: feature_columns()`. Every time-dependent feature sees only sales registered before the sale
month (lag = 1 month).

- **Property:** type, leasehold, new build.
- **Location:** x/y km from Charing Cross, distance, bearing, two rotated coordinate pairs.
- **Time:** months since 2010, calendar month.
- **Area price levels:** shrunk trailing means of (log price − index) in the same **postcode** (60 months), **street**
  (60), **sector** (24) and **district** (24), each with its sale count.
- **Market level:** `log_index` (rung B).
- **Neighbourhood:** 8 IoD 2025 domain scores of the LSOA.
- **Repeat sale:** `prev_value`, `years_since_prev`, `has_prev`, `n_prev_sales` (rung C).
- **EPC:** floor area, energy rating, rooms, construction age, match flag. Only when EPC files are supplied; **not in
  the committed build**.

## Data splits (`configs/base.yaml: split`)

| Set | Period | Rows from |
|---|---|---|
| Train | 2010-01 → 2024-10 | `in_history` (configured cleaning) |
| Inner validation (early stopping) | 2024-11 → 2025-01 | `in_history` |
| Calibration (conformal) | 2025-02 → 2025-07 | `in_eval` (fixed filter) |
| **Test (out of time)** | **2025-08 → 2026-07** | `in_eval` (fixed filter) |

**Production model** (the one in `artifacts/`):
- trained on everything before 2026-02;
- conformal quantiles recalibrated on **2026-02 → 2026-07**;
- serves valuations at the **2026-09** market level (data end + 1 month + registration lag).

## Performance (out-of-time test)

<!-- METRICS -->
TODO(parent): headline table from `reports/evaluation.md`: baselines vs final model, with MdAPE, within ±10/±20%,
80/90% coverage and widths.
<!-- /METRICS -->

### Segments

<!-- SEGMENTS -->
TODO(parent): segment tables (property type, price band, distance band, new build, tenure, repeat sale).
Borough-level results are in `reports/evaluation.md`.
<!-- /SEGMENTS -->

## Ethical considerations

- **Not financial advice.** The disclaimer, a limitations panel and the "check before you decide" list are part of
  the product, not hidden in documentation.
- **Deprivation as a feature.** IoD scores can encode area stigma. They are used for two purposes:
  1. As price predictors. They describe what the market *has paid*, not what an area deserves.
  2. As **one user-weighted criterion** in the optimizer. The user can set its weight to zero, and it never acts
     as a hidden filter unless the user asks for a minimum decile.
- **Fairness of errors.** Error and coverage are reported by borough, price band and type, so systematically worse
  service for some areas is visible rather than averaged away.
- **Privacy.** No personal data is used. Comparables are shown without house numbers. EPC addresses are never
  published.
- **Feedback loops.** Widely used valuations can anchor prices. Showing a *band* instead of a single number
  reduces false precision.

## Caveats

- **Drift breaks exchangeability.** Conformal coverage is guaranteed only when calibration and test data look
  alike. House prices drift, so coverage is *measured* on the later test period and the production model is
  recalibrated on the latest 6 months.
- **Hardest segments.** Flats (no floor area, no lease length), detached houses and homes over £2m have the
  largest errors and the widest or least-covered bands.
- **No property size or condition in this build.** Two homes of the same type on the same street can differ a lot.
  The band reflects this honestly by being wide.
- **Index lag.** The local index trails the market by the registration lag, so sharp turns show up with a delay.
