# Data card

**Dataset:** residential sales within 50 km of Charing Cross, built only from official UK open data. Sale
**history** runs from Jan 1995 to Jul 2026 and feeds the price index and repeat-sale features; model **training rows**
start in 2010. It is rebuilt by `fairvalue download && fairvalue run`. Raw files are never committed;
see [NOTICE.md](../NOTICE.md).

## Sources

| Source | Vintage | Licence | Role | Caveats |
|---|---|---|---|---|
| [HM Land Registry Price Paid Data](https://price-paid-data.publicdata.landregistry.gov.uk/pp-2024.csv) (`pp-{year}.csv`) | 1995 – Aug 2026 (file updated Sep 2026) | OGL v3.0 | **Backbone:** price, date, postcode, address, type, new-build, tenure, category | No size, bedrooms or condition; no lease length; excludes leases ≤ 7 years; category B is a mixed bag (repossessions, buy-to-let, company sales) |
| [OS Code-Point Open](https://api.os.uk/downloads/v1/products/CodePointOpen/downloads?area=GB&format=CSV&redirect) | 2026 | OGL v3.0 | Postcode coordinates (catchment filter, location features) | Live postcodes only |
| [ONS Postcode → OA21 → LSOA21 → LAD best-fit lookup](https://www.arcgis.com/sharing/rest/content/items/c4f84c38814d4b82aa4760ade686c3cc/data) | Nov 2025 | OGL v3.0 | Postcode → LSOA → local authority, **incl. terminated postcodes** | No coordinates; never republished |
| [English Indices of Deprivation 2025, File 7](https://assets.publishing.service.gov.uk/media/691ded56d140bbbaa59a2a7d/File_7_IoD2025_All_Ranks_Scores_Deciles_Population_Denominators.csv) | Published 30 Oct 2025 | OGL v3.0 | 8 neighbourhood features per LSOA; neighbourhood score | England only; one vintage; not comparable with 2019 |
| [ONS Private Rental Market Statistics](https://www.ons.gov.uk/file?uri=/peoplepopulationandcommunity/housing/datasets/privaterentalmarketsummarystatisticsinengland/october2022toseptember2023/privaterentalmarketstatistics231220.xls) | Oct 2022 – Sep 2023 (final edition) | OGL v3.0 | Rent quartiles by local authority × bedrooms | Discontinued; small samples; not quality-adjusted |
| [ONS Price Index of Private Rents](https://www.ons.gov.uk/file?uri=/economy/inflationandpriceindices/datasets/priceindexofprivaterentsukmonthlypricestatistics/21october2026/priceindexofprivaterentsukmonthlypricestatistics.xlsx) | Monthly to Sep 2026 | OGL v3.0 | Uplift of quartiles to latest month; mean rent by property type | Index values and means, not unit-level |
| [MHCLG land value estimates 2023](https://assets.publishing.service.gov.uk/media/69b2d95f912f3f96bf687b1c/Land_value_estimates_for_policy_appraisal_2023.xlsx) | Published Mar 2026 | OGL v3.0 | **Context note only** | Policy-appraisal values, not market values; never scored |
| EPC certificates (optional) | user-supplied | OGL v3.0 + Royal Mail address conditions | Floor area, energy rating, rooms, age | Needs free personal sign-in; not used in the committed build |

## Catchment

- **Centre:** Charing Cross, British National Grid E 530050, N 180380.
- **Serve and evaluate:** postcodes whose centroid is within **50 km** (`catchment.radius_km`).
- **Load ring:** 70 km is kept from the raw files (`catchment.load_ring_km`), so ablation 9 can train on a wider ring.
- **Distance:** straight line on the national grid (metres), which is accurate at this scale.
- **Coordinates:**
  - From Code-Point Open where the postcode is live.
  - Otherwise (terminated postcodes, which older sales still use) from the centroid of the postcode **sector**,
    then the **district**. Every fallback is counted in the provenance notes.

## Cleaning rules and reason codes

Every rule logs a reason code and a row count, and the pipeline asserts **raw rows = kept rows + dropped rows**.

| Stage | Reason code | Rule |
|---|---|---|
| load | `missing_postcode` | PPD row has no postcode |
| load | `outside_load_ring_or_non_england_postcode` | postcode not in the England lookup or beyond 70 km |
| clean | `superseded_record_version` | later version of the same transaction id kept |
| clean | `deleted_record` | PPD record status D |
| clean | `outside_data_window_or_bad_date` | before 1995-01-01 or after 2026-07-31 (Aug 2026 only ~1/3 registered) |
| clean | `property_type_other` | type O (non-residential / other) |
| clean | `duplicate_sale` | same address, date and price |
| history | `ppd_category_not_selected` | category B when only A is selected (ablation 1) |
| history | `price_outside_hard_limits` | below £10k or above £20m (ablation 2) |
| history | `non_positive_price` | price ≤ 0 |
| history | `outside_training_ring` | beyond `train_ring_km` (50 km; 70 km in ablation 9) |
| history | `robust_outlier_mad_z>4.0` | \|log price − local index\| more than 4 robust SDs (ablation 2) |

### Two flags instead of one filter: `in_history` vs `in_eval`

- **`in_history`** marks rows that pass the *configured* rules. They train the model and feed the index and area
  features. Ablations change these rules.
- **`in_eval`** marks rows that pass a *fixed* filter: category A, D/S/T/F, £10k–£20m, inside 50 km. Calibration
  and test rows come only from here.

**Why?** If removing outliers also removed them from the test set, the ablation would look better simply because the
hard cases disappeared. With a fixed test set, every ablation is scored on exactly the same sales.

### Long history, recent training rows

Sales from **1995** onwards are kept as *history*, while model **training rows** start in **2010**
(`split.train_start`).

- **Why the long history?** Older sales are cheap, strong evidence for two features:
  - the local price index, which is better anchored;
  - the repeat-sale features. A home last sold in 2003 now has a known previous price.
- **Why recent training rows?** The price relationships the model learns should reflect today's market, not
  1990s ones.

**Measured effect on the final model** (ablation H):
- MdAPE fell from **10.1% to 9.5%**;
- the share of test sales with a previous registered sale rose from **51% to 76%**.

## Provenance (real data run)

<!-- PROVENANCE -->
Taken from `reports/provenance.md` (full table and SHA-256 checksums of all 34 source files are there).

| Stage | Reason | Rows |
|---|---|---:|
| | **Raw rows read** (PPD 1995–2026, all England and Wales) | **31,610,742** |
| load | `missing_postcode` | 50,792 |
| load | `outside_load_ring_or_non_england_postcode` | 23,177,907 |
| clean | `superseded_record_version` / `deleted_record` | 0 / 0 |
| clean | `outside_data_window_or_bad_date` (mainly Aug 2026) | 4,289 |
| clean | `property_type_other` | 143,902 |
| clean | `duplicate_sale` | 10,129 |
| history | `ppd_category_not_selected` (category B) | 304,161 |
| history | `price_outside_hard_limits` | 2,276 |
| history | `outside_training_ring` (50–70 km) | 1,592,708 |
| history | `robust_outlier_mad_z>4.0` | 75,310 |
| | **Rows kept in history** (raw = kept + dropped, asserted) | **6,249,268** |

**Notes:**
- **Postcode coordinates inside the 70 km ring:**
  - 388,706 come from Code-Point Open;
  - 243,188 from the sector centroid (mostly terminated postcodes);
  - 13,939 from the district centroid.
- 1,709 postcodes have no LSOA/IoD match; their deprivation features are left missing.
- The 75,310 robust outliers leave training but **stay in the evaluation pool**: the fixed test filter does not use
  the MAD rule. Dropping them there would hide hard cases from the test.
- No EPC data was used in this build.
<!-- /PROVENANCE -->

## Known gaps

- **No EPC in this build.** Floor area, the largest missing price driver, is absent; the matcher and EPC ablations
  (3, 4) run only when EPC files are present. The matcher is checked on a simulated golden sample instead
  (`reports/ablation_report.md`, ablation 4).
- **No lease length**: this matters for flats.
- **Terminated postcodes** get sector-centroid coordinates, which locate them less precisely.
- **August 2026 excluded** because registration lag leaves it about a third complete.
- **Rents are area-level** guides (local authority), from a discontinued quartile series uplifted with an index.
- **IoD 2025** is a single vintage applied to all years.
