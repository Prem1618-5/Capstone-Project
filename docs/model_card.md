# Model card: fair-value engine (v2)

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
| **C** | **Repeat-sale** features: previous price (index-adjusted), years since, sale count, index change since previous sale | Strong signal: 72.5% of test homes sold before (history since 1995) |
| **D** | **Normalized split-conformal** intervals by **property type × sold before?**, 80% and 90% | Locally adaptive residual scaling $\sigma(x)$ + Mondrian quantiles $q_g$, honest across price and distance segments |

**LightGBM settings** (`configs/base.yaml: model.lgbm`):
- median-aligned L1 objective (`regression_l1`), learning rate 0.05, 255 leaves, ≥60 rows per leaf;
- 80% feature and row subsampling, L2 regularisation 3.0;
- early stopping (L1 metric) on the last 3 training months;
- then a refit on train + those months for 1.05 × the best number of rounds.

## Features (42 total)

`data/features.py: feature_columns()`. Every time-dependent feature sees only sales registered before the sale
month (lag = 1 month).

- **Property (5):** `property_type`, `is_leasehold`, `is_new_build`, `has_saon`, `paon_is_named`.
- **Location (8):** `x_km`, `y_km` from Charing Cross, `dist_km`, `bearing`, two rotated coordinate pairs (`rot30_a/b`, `rot60_a/b`).
- **Time (2):** `month_index` (months since 2010), `calendar_month`.
- **Area price levels & momentum (13):** shrunk trailing means of `(log price − index)` in the same **postcode × type** (60 months), **sector × type** (24), **postcode** (60), **street** (street + postcode district, 60), **sector** (24) and **district** (24), each with its sale count, plus `sector_momentum` (12m − 24m).
- **Market level (1):** `log_index` (rung B).
- **Neighbourhood (8):** 8 IoD 2025 domain scores of the LSOA (`imd_score`, `imd_income`, `imd_employment`, `imd_education`, `imd_health`, `imd_crime`, `imd_barriers`, `imd_living_env`).
- **Repeat sale (5):** `prev_value`, `years_since_prev`, `has_prev`, `n_prev_sales`, `index_change_since_prev` (rung C).
- **EPC (optional):** floor area, energy rating, rooms, construction age, match flag. Only when EPC files are supplied; **not in the committed build**.

## Data splits (`configs/base.yaml: split`)

Sale **history** from 1995 feeds the index and the repeat-sale and area features. Training **rows** start in 2010
(`split.train_start`), so the model learns today's price relationships.

| Set | Period | Rows from |
|---|---|---|
| Train | 2010-01 → 2024-10 | `in_history` (configured cleaning) |
| Inner validation (early stopping) | 2024-11 → 2025-01 | `in_history` |
| Calibration (conformal) | 2025-02 → 2025-07 | `in_eval` (fixed filter) |
| **Test (out of time)** | **2025-08 → 2026-07** | `in_eval` (fixed filter) |

**Production model** (the one in `artifacts/model/lgbm_model.txt.gz`, built by `fairvalue export`):
- trained on **2,647,857** rows from 2010 up to **2026-01**;
- normalized conformal residual scale & quantiles calibrated on **55,798** sales (**2026-02 → 2026-07**);
- serves valuations at the **2026-09** market level (data end + 1 month + registration lag).

## Performance (out-of-time test)

<!-- METRICS -->
**Test set:** 130,792 sales, Aug 2025 – Jul 2026, never seen in training or calibration.

| Model | MdAPE | ±10% | ±20% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---:|---:|---:|
| Baseline: area median by type | 17.4% | 31.2% | 55.6% | 79.2% | 89.3% | 71% |
| Baseline: linear (ridge) | 11.8% | 43.6% | 71.1% | 79.0% | 89.3% | 44% |
| **Fair-value engine (v2)** | **9.2%** | **53.2%** | **79.0%** | **77.9%** | **88.8%** | **35%** |

**Coverage:**
- **Calibration period:** 80.5% / 90.5%, by construction (`79,434` evaluation calibration sales).
- **Test, month by month** (`reports/coverage_by_month.csv`): 76.1–79.9% for the 80% band and 87.7–90.1% for the
  90% band. Mild, stable under-coverage, with no collapse over the year.
- **Why normalized conformal + "type × sold before?" groups:** v1 Mondrian bands under-covered expensive homes (`37.0%` 80% coverage above £2m) and over-covered £250k–500k homes (`84.6%`). Adding the 5-fold cross-fitted residual-scale model $\sigma(x)$ lifted `>£2m` 80% coverage to **61.7%**, `£1m–2m` to **76.9%**, and Central London (`0–10 km`) to **75.9%**, while tightening £250k–500k width from **37% to 31%**.

**Top drivers** (share of LightGBM gain in `reports/evaluation.md` / production model):

| Feature | Eval Gain | Prod Gain |
|---|---:|---:|
| `postcode_type_level` (postcode × type price level) | 26.5% | 25.4% |
| `prev_value` (previous sale, index-adjusted) | 14.9% | 15.1% |
| `street_level` (street price level) | 6.1% | 6.2% |
| `index_change_since_prev` (market growth since prior sale) | 4.5% | 4.6% |
| `month_index` (time trend) | 3.6% | 3.6% |
| `years_since_prev` (holding period) | 2.9% | 3.0% |
| `sector_type_level` (sector × type price level) | 2.8% | 2.8% |
| `postcode_level` (postcode all-type level) | 2.7% | 2.8% |
| `log_index` (local LAD × type market index) | 2.5% | 2.5% |

Together, fine-grained type-specific location levels and the home's own sale history account for over 65% of total model gain.
<!-- /METRICS -->

### Segments

<!-- SEGMENTS -->
| Segment | n | MdAPE | ±10% | Cov 80 | Cov 90 | Width 80 |
|---|---:|---:|---:|---:|---:|---:|
| **Type:** Terraced | 36,698 | 7.8% | 60.1% | 78.6% | 89.4% | 31% |
| Semi-detached | 28,227 | 8.8% | 55.3% | 78.6% | 89.2% | 34% |
| Flat/maisonette | 48,255 | 10.0% | 50.0% | 76.7% | 87.9% | 37% |
| Detached | 17,612 | 11.6% | 44.7% | 78.8% | 89.6% | 45% |
| **Price:** <£250k | 10,889 | 14.2% | 38.9% | 63.5% | 75.3% | 40% |
| £250k–500k | 57,720 | 7.9% | 59.7% | 79.5% | 90.5% | 31% |
| £500k–1m | 48,204 | 9.2% | 53.4% | 80.4% | 90.9% | 36% |
| £1m–2m | 11,385 | 13.0% | 40.7% | 76.9% | 87.9% | 49% |
| >£2m | 2,594 | 25.1% | 23.2% | 61.7% | 75.3% | 70% |
| **Distance:** 0–10 km | 28,609 | 12.0% | 43.6% | 75.9% | 87.6% | 41% |
| 10–20 km | 36,735 | 9.1% | 53.7% | 78.2% | 89.1% | 35% |
| 20–35 km | 32,584 | 8.4% | 56.9% | 78.8% | 89.3% | 33% |
| 35–50 km | 32,864 | 8.3% | 57.5% | 78.6% | 89.1% | 32% |
| **History:** Sold before | 94,815 | 8.2% | 57.9% | 77.6% | 88.6% | 32% |
| First sale in data | 35,977 | 12.9% | 40.8% | 78.7% | 89.4% | 52% |
| **Tenure:** Freehold | 81,331 | 8.8% | 55.4% | 78.7% | 89.4% | 34% |
| Leasehold | 49,461 | 10.1% | 49.7% | 76.6% | 87.8% | 37% |
| **New build:** Existing | 128,010 | 9.1% | 53.6% | 77.9% | 88.8% | 35% |
| New build | 2,782 | 15.5% | 34.7% | 80.4% | 92.2% | 61% |

**Boroughs** (MdAPE, 80% / 90% coverage):

| Best 3 | MdAPE | Cov 80 / 90 | Worst 3 | MdAPE | Cov 80 / 90 |
|---|---:|---:|---|---:|---:|
| Crawley | 6.4% | 83.1% / 92.4% | Camden | 15.7% | 74.8% / 87.4% |
| Harlow | 6.7% | 82.2% / 92.7% | Westminster | 18.9% | 74.0% / 86.7% |
| Thurrock | 7.0% | 80.9% / 90.4% | Kensington and Chelsea | 21.5% | 70.9% / 84.3% |

**What this tells us:**
- **Normalized bands improve extreme fairness:** `£1m–2m` 80% coverage rose from `65.0%` (v1) to `76.9%` (v2) and `>£2m` rose from `40.3%` to `61.7%`, though `<£250k` (`63.5%`) and `>£2m` (`61.7%`) still under-cover relative to the mid-market (`79.5%–80.4%`).
- **Prime central London remains hardest:** Kensington & Chelsea (`21.5%` MdAPE) and Westminster (`18.9%`) show widest uncertainty (`60–63%` 80% width) due to unmeasured floor area, lease length, and bespoke trophy properties.
- **New builds:** Their bands are wide (`61%`) because they have no prior sale history.

All 79 evaluated boroughs are listed in `reports/evaluation.md`.
<!-- /SEGMENTS -->

## Strong-tier gates (proposal section 3)

- [x] **Single-digit median error out of time:** **9.19% MdAPE** (`53.2%` within ±10%) on 130,792 unseen sales (Aug 2025 – Jul 2026), with full segment tables reported.
- [x] **Interval coverage within ~3 pp of nominal:** **77.9%** (80% band), **88.8%** (90% band), holding at **78.1% / 88.7%** even during the Oct 2022 – Sep 2023 rate-shock stress test.
- [ ] **Published sales-to-EPC match rate and provenance logs:** *partly met.*
  - Provenance logs are published in `reports/provenance.md` (`31,791,593` raw rows reconciled).
  - The real EPC match rate is pending EPC access, which needs a personal sign-in. Until then, the matcher's
    precision and recall are measured on a simulated golden sample (ablation 4: `100.0%` precision, `100.0%` recall).
- [x] **Ablation study of data decisions vs model choice:** see `reports/ablation_report.md` and `reports/before_after_comparison.md`.
- [x] **Tests, CI, data card, model card, one-command run, demo app:** `make test`, `.github/workflows/ci.yml`,
  `docs/`, `make all`, `make app`, `frontend/` React UI + FastAPI `/docs`.
- [ ] **Deployed demo:** Docker image and hosting guide in `docs/deployment.md`.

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
- **Hardest segments.** Flats (no floor area, no lease length), detached houses, first sales, homes over £1m and
  prime central London have the largest errors. Bands under-cover the price extremes (see Segments).
- **No property size or condition in this build.** Two homes of the same type on the same street can differ a lot.
  The band reflects this honestly by being wide.
- **Index lag.** The local index trails the market by the registration lag, so sharp turns show up with a delay.
