# Architecture

There are five layers. Each layer talks to the next only through a **written data contract**, so team members can
build in parallel against synthetic data (proposal sections 10 and 13.2).

```
official sources -> data pipeline -> models -> service layer -> API / web app
     (raw files)     clean_sales      area_index   predict          FastAPI
                     model_features   predictor    scorecard        Streamlit
```

| Layer | Code | Output |
|---|---|---|
| Sources | `data/sources.py` (download + one reader per native format), `data/geo.py` | tidy frames |
| Pipeline | `data/cleaning.py`, `data/epc_match.py`, `data/features.py` | contracts 1 and 2 |
| Models | `models/price_index.py`, `models/estimators.py`, `models/conformal.py`, `models/fairvalue_model.py` | contracts 3 and 4 |
| Service | `service.py`, `invest/{rent,scorecard,optimizer}.py` | contract 5 |
| Clients | `api/main.py` (FastAPI), `frontend/` (React + Vite SPA), `app/streamlit_app.py` | HTTP / UI |

`pipeline.py` runs all of it with one command and writes `reports/` and `artifacts/`:
- `fairvalue run` does prepare → evaluate → production fit → export.
- `fairvalue export` repeats only the production fit and export, reusing the saved evaluation.
- Prepared data (clean sales + features + index) is cached per data configuration in
  `data/interim/prepared_<key>/`, so reruns and ablations resume instead of rebuilding.

## The five data contracts

### 1. `clean_sales` (`data/cleaning.py: CLEAN_SALES_COLUMNS`)
One row per kept sale.

| Column | Meaning |
|---|---|
| `transaction_id`, `price`, `date`, `month` | HMLR identifier, £ price, completion date, `Period[M]` |
| `postcode`, `sector`, `district`, `lad`, `lad_name` | geography (`lad` = local authority district code) |
| `property_type` (D/S/T/F), `new_build` (Y/N), `tenure` (F/L), `ppd_category` (A/B) | PPD attributes |
| `address_key`, `paon`, `saon`, `street`, `town` | normalised `SAON\|PAON\|STREET\|POSTCODE` key + raw parts |
| `easting`, `northing`, `dist_km` | British National Grid coordinates; distance from Charing Cross |
| `in_history` | passes the **configured** cleaning (training, index, area features) |
| `in_eval` | passes the **fixed** evaluation filter (calibration and test rows) |

### 2. `model_features` (`data/features.py: build_model_features`)
Contract 1's identifiers, plus these columns:

- **Features (42 without EPC)**, listed by `feature_columns(cfg, epc_available)`:
  - property (5): `property_type` (categorical), `is_leasehold`, `is_new_build`, `has_saon`, `paon_is_named`;
  - location (8): `x_km`, `y_km`, `dist_km`, `bearing`, `rot30_a/b`, `rot60_a/b`;
  - time (2): `month_index`, `calendar_month`;
  - area levels & momentum, past-only and shrunk (13): `postcode_type_level/n`, `sector_type_level/n`, `postcode_level/n`, `street_level/n`, `sector_level/n`, `district_level/n`, `sector_momentum`;
  - rung B (1): `log_index`;
  - neighbourhood (IoD 2025, 8): `imd_score`, `imd_income`, `imd_employment`, `imd_education`, `imd_health`,
    `imd_crime`, `imd_barriers`, `imd_living_env`;
  - rung C (5): `prev_value`, `years_since_prev`, `has_prev`, `n_prev_sales`, `index_change_since_prev`;
  - EPC, only when supplied: `floor_area`, `energy_rating_num`, `habitable_rooms`, `age_band_year`, `epc_matched`.
- `target`: `log(price) - log_index` (log target with rung B on), or the raw ratio.
- `log_index_row`: converts predictions back to £.
- `split`: one of `train | inner_valid | calib | test | none`.
  - Training rows start at `split.train_start` (2010).
  - Older history rows (from 1995) are `none`. They are never trained on, but feed the index, area levels and
    previous-sale features.

### 3. `area_index` (`models/price_index.py: build_area_index`)
`lad, property_type, month_id, month, log_index, index (base 100), n_window`. It covers one row per local authority ×
type × month, plus an `ALL` pseudo-LAD as a catchment-wide fallback. `growth_stats()` derives `appreciation`,
`volatility` and `growth_1y` from it.

### 4. Predict interface (`api/schemas.py`, `models/fairvalue_model.py`)
- **In:** a `PropertyProfile` with `postcode`, `property_type`, `tenure`, `new_build`, and optional
  `previous_price`, `previous_date` (YYYY-MM), `floor_area` and `asking_price`.
- **Out:** a `PredictResponse` with `point`, `lo80`, `hi80`, `lo90`, `hi90` and `valuation_month`.
  - It also returns the location (`postcode`, `sector`, `district`, `lad`, `lad_name`) and `location_precision`.
  - Context fields: `drivers` (TreeSHAP % effects), `comparables`, `quote_check` and `warnings`.
- Internally, `FairValueModel.predict_frame(df)` returns `pred, lo80, hi80, lo90, hi90`. The evaluation harness
  accepts any object with this method.
- Intervals come from **normalized split-conformal** calibration (`conformal.py`): a 5-fold cross-fitted LightGBM residual-scale model $\sigma(x)$ multiplied by Mondrian quantiles per **property type × `has_prev`** group.

### 5. Scorecard and optimizer interface (`invest/scorecard.py`, `invest/optimizer.py`)
- **Scorecard** (`SCORECARD_COLUMNS`), one row per postcode district × property type:
  - price: `district, lad, lad_name, property_type, n_sales_12m, price_mid, lo80, hi80, lo90, hi90`;
  - rent and yield: `rent_lq, rent_median, rent_uq, yield_low, yield_mid, yield_high`;
  - growth: `appreciation, volatility, growth_1y`;
  - neighbourhood: `imd_score, imd_decile, imd_crime, imd_living_env, neighbourhood_score`;
  - place: `lat, lon, dist_km, land_value_note`.
- **Request** (`OptimizeRequest`):
  - `budget`, `property_types`, and `weights` (appreciation, yield, neighbourhood, stability);
  - filters: `max_distance_km`, `min_imd_decile`, `conservative`, `n_results`, `min_sales`;
  - portfolio mode (optional): `portfolio_budget`, `portfolio_size`, `max_per_lad`.
- **Response:**
  - `options`: ranked rows with per-criterion `scores` and `contributions`, plus `total_score`, `robustness`,
    `pareto` and `flags`;
  - `portfolio`, `n_feasible`, `weights`, `check_before_you_decide`, `caveats`.

## Artifacts served by the app (`artifacts/`, written by `pipeline.export_artifacts`)

| File | Content |
|---|---|
| `model/` | `lgbm_model.txt.gz` (gzipped LightGBM model) + `model_meta.json` (features, target, conformal quantiles) |
| `meta.json` | data cut, serving month, headline metrics, segment tables, rent metadata, attribution |
| `geo_postcodes.parquet` | catchment postcodes → coordinates, LAD, street key, deprivation |
| `area_index.parquet` | contract 3 for catchment LADs |
| `area_levels.parquet` | latest postcode / street / sector / district price levels at the serving month |
| `comparables.parquet` | last 12 months of sales, without house numbers |
| `scorecard.parquet` | contract 5 scorecard |
| `rent_by_bedroom.parquet`, `rent_by_type.parquet` | area rent quartiles |

## Leakage controls (proposal 7.2)

| Risk | Control | Where |
|---|---|---|
| Random splits leak the future | Splits by date: train (from `train_start`) < `inner_valid` < `calib_start` <= calib < `test_start` <= test. History rows before `train_start` feed only past-only features | `features.assign_splits` |
| Sales appear in the registry with a delay | Features for month *m* only see sales up to *m − 1 − lag* (`as_of_lag_months`) | `price_index`, `features` |
| Index built with future prices | Trailing-window medians, forward-fill only; no back-fill from later data | `price_index.build_area_index` |
| Area encodings leak the row's own price | Past-only cumulative sums; the current month is never included | `features.trailing_group_sum` |
| Cleaning flatters the test set | Test and calibration rows use a **fixed** filter (`in_eval`) that ablations never change | `cleaning.clean_sales` |
| Outlier rule peeks at test data | MAD scale is estimated on rows before `calib_start` only | `cleaning.mad_outliers` |
| Intervals tuned on the test period | Conformal quantiles come from the calibration period, which lies strictly between train and test | `conformal.py` |

These are checked automatically by `tests/test_leakage.py`. The tests corrupt every price after a cut date and
assert that every earlier index value and feature is unchanged.
