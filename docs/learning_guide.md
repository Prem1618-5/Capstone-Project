# Learning guide

Short notes on every idea in the project. Each topic answers three questions: **What** is it, **Why** is it here, and
**Where** is it in the code. Read them in order the first time, because later topics build on earlier ones.

---

## 1. Time-aware splits and leakage
**What.** We train on the past (2010 – Oct 2024), tune intervals on the next six months (Feb – Jul 2025), and test on
the most recent year (Aug 2025 – Jul 2026). We never split at random. Older sales (1995 – 2009) are used only as
history for past-only features (see 3b).
**Why.** A random split lets the model peek at next month's prices of the same street, which inflates accuracy. Real
users always predict *forward* in time. "Leakage" is any path by which information the model would not have at
prediction time sneaks into training.
**Where.** `features.assign_splits`, `tests/test_leakage.py` (corrupts future prices and checks the past is unchanged).

## 2. Log target
**What.** The model predicts `log(price)` rather than `price`.
**Why.** Prices are skewed: a £5m house would dominate a squared-error loss. On a log scale, errors become
*percentages* (0.1 in logs ≈ 10%), which is how people judge valuations. Intervals become multiplicative, for
example ×0.85 to ×1.18.
**Where.** `features.build_model_features` (target), ablation 8 (log vs raw).

## 3. Local price index (rung B) and registration lag
**What.** For every borough × property type × month we compute the median log price of recent sales. The model then
learns `log price − index`, a property's premium over its local market, and we add the index back at prediction.
**Why.** Trees cannot extrapolate. If prices rise after training, a tree keeps predicting old levels. The index carries
the market level forward, while the trees learn the stable "this street is 20% above the borough" part. Sales reach
the registry weeks after completion, so month *m* only uses sales up to *m − 2* (`as_of_lag_months: 1`).
**Where.** `models/price_index.py`, ablation 7.

### 3b. Long sale history, recent training rows
**What.**
- Sales since **1995** are kept as *history*. They feed the local index and the repeat-sale and area features.
- The model only **trains** on sales from **2010** (`split.train_start`).

**Why.**
- History is evidence. A home last sold in 2003 now has a known previous price, so the share of test homes with a
  previous sale rose from 51% to 76%, and MdAPE fell from 10.1% to 9.5%.
- Training on 1990s rows would teach the model old price relationships.

This is a pure *data* decision with a bigger payoff than most model tweaks.
**Where.** `configs/base.yaml` (`data_window.start`, `split.train_start`), ablation H.

## 4. Shrinkage: `(n·mean + K·prior) / (n + K)`
**What.** A weighted average of a small group's own mean and a broader prior, weighted by group size `n` against a
strength `K`.
**Why.** One sale in a postcode is weak evidence, while 200 sales are strong. Shrinkage trusts each group exactly as
much as its data allows. With `n = 0` you get the prior, and as `n` grows you approach the group mean. The area
levels shrink toward 0, meaning "same as the borough index".
**Where.** `price_index.build_area_index` (K = 20), `features.LEVELS` (K = 3 / 3 / 5 / 10).

## 5. Past-only area encodings with cumulative sums
**What.** For each sale we need "the average price premium in its postcode over the previous 60 months, excluding
this month". We sort history by (group, month), take one running sum, and answer every query with two binary
searches: `sum = csum[hi] − csum[lo]`.
**Why.** Encoding a location by its *own* average price (target encoding) leaks the answer if the row itself or
future rows are included. Doing it past-only removes the leak. Doing it with cumulative sums keeps it fast on
millions of rows: O(N log N) instead of a loop.
**Where.** `features.trailing_group_sum`.

## 6. Gradient-boosted trees
**What.** An ensemble of small decision trees. Each new tree fits the errors left by the previous ones, with a small
learning rate. We use LightGBM.
**Why.** It handles mixed data, missing values and interactions (such as "flats near the centre") without manual
feature engineering, and it is the standard strong baseline on tabular data. Early stopping on the last training
months picks how many trees to keep.
**Where.** `models/estimators.py: LGBMModel`; ablation M compares it with ridge, HistGradientBoosting and the area
median.

## 7. Conformal prediction
**What.** We turn any point prediction into an interval with a coverage promise.
1. On calibration sales the model never saw, compute the errors `s = |y − ŷ|` (in logs).
2. Take the `⌈(n+1)·0.8⌉`-th smallest error as `q`.
3. The interval for a new sale is `ŷ ± q`.

**Worked example.** Take 9 calibration errors: 0.02, 0.03, 0.05, 0.06, 0.08, 0.10, 0.12, 0.15, 0.30. For 80%,
`⌈10 × 0.8⌉ = 8`, so `q = 0.15`. If `ŷ = log(£400k)`, the band is £400k × e^±0.15 ≈ **£344k – £465k**.
**Why.** It needs no distribution assumptions, and coverage is *guaranteed* if calibration and test data look alike.
Prices drift, so we **measure** coverage on the later test period instead of trusting the guarantee.
**Where.** `models/conformal.py`, `reports/coverage_by_month.csv`.

## 8. Mondrian conformal
**What.** Conformal prediction done separately inside groups. Here the groups are **property type × "sold before?"**,
which makes 8 groups.
**Why.** Some homes are easier to price than others. One shared `q` is too wide for easy cases and too narrow for
hard ones, even when overall coverage looks fine. A real example from this project:
- Grouping by type alone gave homes that sold before 88.6% coverage for the 80% band, but first sales only 72.3%.
- Adding "sold before?" as a group brought both to about 79%.

Always check coverage *by segment*.
**Where.** `ConformalCalibrator(method="mondrian", group_by=["property_type", "has_prev"])`.

## 9. Evaluation metrics
| Metric | Meaning |
|---|---|
| **MdAPE** | median of \|predicted − actual\| / actual. "Typical" error, robust to a few wild sales |
| **Within ±10% / ±20%** | share of sales predicted that closely. Comparable to what valuation vendors report |
| **Coverage 80/90** | share of actual prices inside the band. Should match 80% / 90% |
| **Width** | median (upper − lower) / point. Narrower is more useful *if* coverage holds |

Always read segment tables (type, price band, borough), not just the headline. **Where:** `evaluation/metrics.py`.

## 10. Ablation and paired bootstrap
**What.** Change one decision, retrain, and score on the *same* test sales. To see whether a 0.3 pp change is real,
resample the test sales with replacement 200 times. Each time, compute both models' MdAPE on the *same* resample
(this is what "paired" means), then take the 2.5th – 97.5th percentiles of the difference.
**Why.** This is the project's research question: data decisions vs model choice. Pairing removes the noise of
*which* sales happen to be in the test set.
**Where.** `evaluation/ablation.py`, `harness.paired_bootstrap_mdape`.

## 11. Address matching and the number-token guard
**What.** Sales and EPC certificates share no ID. We normalise both addresses (APARTMENT → FLAT, RD → ROAD), try an
exact match within the postcode, then a fuzzy match (`rapidfuzz` token-set ratio ≥ 88). A fuzzy match is allowed
only if the **numbers** in both addresses are identical.
**Why.** "Flat 3, 12 High St" and "Flat 4, 12 High St" are about 95% similar as strings but are different homes.
Without the guard, fuzzy matching would quietly attach the wrong floor area to many London flats.
**Where.** `data/epc_match.py`; precision and recall on a simulated golden sample appear in ablation 4.

## 12. Gross yield
**What.** `yield = 12 × monthly rent / price`. The range combines the extremes:
- low = rent lower quartile / price upper bound;
- mid = median rent / point price;
- high = rent upper quartile / price lower bound.

**Why.** Rent and price are both uncertain, so a single yield hides the risk. It is *gross*: no service charges,
voids, tax or mortgage costs.
**Where.** `invest/scorecard.py`.

## 13. Weighted-sum scoring with percentile normalisation
**What.**
1. Each criterion (appreciation, yield, neighbourhood, stability) becomes a 0–1 score: its percentile rank across
   the whole catchment.
2. Total = Σ weight × score, with the weights normalised to sum to 1.

**Why.** Percentiles put £, % and index scores on one scale and resist outliers. Ranking against the *whole*
catchment means a score does not change just because you changed your budget. The weights make the user's
priorities explicit.
**Where.** `invest/optimizer.py`.

## 14. Pareto front
**What.** An option is Pareto-optimal if no other option is at least as good on every criterion and strictly better on
one.
**Why.** It shows which options are defensible for *some* set of priorities, without choosing weights.
**Where.** `optimizer.pareto_mask`.

## 15. Dirichlet robustness
**What.** We draw 200 random weight vectors centred on yours (a Dirichlet distribution, concentration 20) and count
how often each option stays in the top N.
**Why.** If an option is top-ranked only at exactly your weights, it is fragile. A robustness of 0.9 means it holds
up under small changes of mind.
**Where.** `optimizer.robustness`.

## 16. Integer programming for a portfolio
**What.** Choose up to *k* areas under one total budget:

```
maximise    Σ score_i · x_i
subject to  Σ price_i · x_i ≤ total_budget
            Σ x_i ≤ k
            Σ_{i in borough b} x_i ≤ max_per_lad     (for every borough)
            Σ_{i in district d} x_i ≤ 1              (for every district)
            x_i ∈ {0, 1}
```
**Why.** Greedily taking the top-scored options can blow the budget or bunch them in one borough. An integer
programme finds the best *combination*. This is the "optimization" in the project title.
**Where.** `optimizer.solve_portfolio` (`scipy.optimize.milp`).

## 17. Provenance and reproducibility
**What.**
- Every source file is recorded with its URL and SHA-256 checksum.
- Every dropped row is counted with a reason code, and the code asserts raw = kept + dropped.
- All decisions live in one YAML file, and one command rebuilds everything.

**Why.** Anyone can audit how the numbers were made, and every data decision can be switched off for an ablation.
**Where.** `provenance.py`, `configs/base.yaml`, `reports/provenance.md`, `make all`.

---

## Exercises to try

Run each on the synthetic data first (`--config synthetic`, seconds), then on real data. Compare
`reports/evaluation.md` before and after.

1. **No outlier cleaning:** `fairvalue run --set cleaning.outlier_rule=none`. Does MdAPE or coverage move more?
2. **Global vs Mondrian intervals:** `--set conformal.method=global`, or `conformal.group_by=[property_type]`.
   Compare coverage for first sales vs repeat sales in `reports/evaluation.md`.
3. **Ignore the registration lag:** `--set features.as_of_lag_months=0`. Accuracy may "improve". Why is that
   misleading?
4. **Smaller catchment:** `--set catchment.radius_km=25`. Is inner London easier or harder to price?
5. **Short memory:** `--set split.train_years=3`. Compare with ablation 6.
   Then try `--set data_window.start=2010-01-01` (less *history*, same training rows) and watch how many test homes
   lose their previous sale.
6. **Weaker shrinkage:** `--set index.shrink_k=2`. Is the index noisier? Plot it in the app's Area explorer.
7. **Other model families:** `--set model.family=hgb`, then `model.family=ridge`. Is the gap bigger or smaller than
   the biggest data decision?
8. **Optimizer:** in the app, put all weight on yield, then all on neighbourhood. Which areas swap places, and what
   does the robustness column tell you?
