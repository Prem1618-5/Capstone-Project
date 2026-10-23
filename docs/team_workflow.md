# Team workflow

This maps the proposal's six workstreams (section 13) onto this repository. Each member owns modules and tests,
and works against the **synthetic dataset** (`make demo`, ~30 s) until upstream real data is ready. The synthetic
data is written in the same raw formats as the official files, so code never needs to know which one it is reading.

| Track | Member | Workstream | Owns (code) | Owns (tests / docs) | Phases |
|---|---|---|---|---|---|
| Data | 1 | Ingestion & provenance | `data/sources.py`, `data/geo.py`, `data/cleaning.py`, `provenance.py`, `configs/` | `tests/test_data_pipeline.py`, data card, `NOTICE.md` | P0, P1, P8 (benchmark packaging) |
| Data | 2 | Integration & features | `data/epc_match.py`, `data/features.py`, `data/postcodes.py` | `tests/test_epc_match.py`, feature dictionary in `architecture.md` | P2 |
| Prediction | 3 | Modelling | `models/estimators.py`, `models/price_index.py`, `models/fairvalue_model.py` | `tests/test_index.py`, model card | P3, P4, stretch rung C |
| Prediction | 4 | Evaluation, uncertainty, ablation | `models/conformal.py`, `evaluation/*` | `tests/test_conformal.py`, `tests/test_leakage.py`, ablation report | P3, P5, P8 (lead), stretch stress test |
| Product | 5 | Rent, yield, optimizer | `invest/rent.py`, `invest/scorecard.py`, `invest/optimizer.py` | `tests/test_invest.py` | P6 |
| Product | 6 | Platform, app, quality | `service.py`, `api/`, `app/`, `Dockerfile`, `Makefile`, CI | `tests/test_api.py`, README, deployment | P0, P7, P8 |

`data/synthetic.py` and `pipeline.py` are shared. Changes to them are reviewed by one member from each track that
the change affects.

## Contracts and who meets at each

| # | Contract | From → to | Defined in | Test that guards it |
|---|---|---|---|---|
| 1 | `clean_sales` | 1 → 2 | `cleaning.CLEAN_SALES_COLUMNS` | `test_data_pipeline.py` |
| 2 | `model_features` | 2 → 3, 4 | `features.feature_columns`, `assign_splits` | `test_data_pipeline.py`, `test_leakage.py` |
| 3 | `area_index` | 3 → 4, 5 | `price_index.build_area_index` | `test_index.py`, `test_leakage.py` |
| 4 | Predict interface | 3 → 4, 6 | `FairValueModel.predict_frame`, `api/schemas.py` | `test_api.py`, `test_conformal.py` |
| 5 | Scorecard / optimizer | 5 → 6 | `invest/scorecard.SCORECARD_COLUMNS`, `optimizer.optimize` | `test_invest.py`, `test_api.py` |

A change to a contract needs the consumer's approval in the PR and an updated `docs/architecture.md`.

## Working rules (proposal 13.4)

- **Partner review:**
  - 1 ↔ 2, 3 ↔ 4 and 5 ↔ 6 review each other's pull requests.
  - CI (lint, tests, synthetic end-to-end run) must be green before merge.
- **Each member writes:**
  - tests for their own module;
  - their section of the data card, model card and ablation report.
- **Weekly integration check:**
  - run `make demo && make test`, plus `make run` on real data when it changes;
  - the integration owner rotates weekly.
- **Stretch items start only after the Strong gates are met:**
  - rung C (3), stress test (4), benchmark packaging (1);
  - classic baseline comparison (3, 4), user conversations (5, 6).

## Typical loop for one change

```bash
git checkout -b feat/outlier-rule-iqr
# edit the module + its test; add a config switch in configs/base.yaml
make demo && make test && make lint          # seconds, offline (synthetic data)
fairvalue ablate --config synthetic --only 2 # check the ablation harness picks it up
fairvalue run --set cleaning.outlier_rule=iqr  # real data, when ready
```
