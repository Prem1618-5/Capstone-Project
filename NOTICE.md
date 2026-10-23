# Data licences and attribution

The code is MIT-licensed (see `LICENSE`). The **data** comes from official UK open
sources, each under its own terms. This file records what we use, how we credit it,
and what we do and do not republish.

## Attribution (shown in the app and API `/info`)

> Contains HM Land Registry data © Crown copyright and database right 2026. This data is
> licensed under the Open Government Licence v3.0.
>
> Contains OS data © Crown copyright and database right 2026 (Code-Point Open).
> Contains Royal Mail data © Royal Mail copyright and database right 2026.
> Contains National Statistics data © Crown copyright and database right 2026.
>
> English Indices of Deprivation 2025, Ministry of Housing, Communities and Local
> Government (MHCLG), Open Government Licence v3.0.

## Sources

| Source | Publisher | Licence | How we use it |
|---|---|---|---|
| Price Paid Data (2010–2026) | HM Land Registry | OGL v3.0 | Sale prices: the training target and comparables |
| Code-Point Open | Ordnance Survey | OGL v3.0 (contains Royal Mail and National Statistics data) | Postcode coordinates, catchment filter |
| Postcode to OA21/LSOA21/LAD best-fit lookup (Nov 2025) | ONS | OGL v3.0 (contains OS and Royal Mail data) | Postcode → LSOA → local authority join |
| Private Rental Market Statistics (Oct 2022–Sep 2023, final edition) | ONS (VOA data) | OGL v3.0 | Rent quartiles by bedrooms |
| Price Index of Private Rents (Oct 2026 release) | ONS | OGL v3.0 | Rent uplift to latest month; rent by property type |
| English Indices of Deprivation 2025 (File 7) | MHCLG | OGL v3.0 | Neighbourhood features and score |
| Land value estimates for policy appraisal 2023 | MHCLG | OGL v3.0 | **Context note only**, never scored |
| Energy Performance Certificates (optional) | MHCLG/DESNZ | OGL v3.0 for data; **Royal Mail address conditions** | Floor area and energy rating, only if you supply the files |

## What we republish, and what we never do

**In this repository (`artifacts/`, `reports/`):**
- The trained model and its conformal quantiles.
- Derived, coarse-geography tables: price indices by local authority, district × type
  scorecard, area rent quartiles and aggregate area price levels.
- Recent sales comparables from Price Paid Data, **without house numbers or flat names**.
- Postcode coordinates and local authority codes for postcodes inside the catchment, from
  Code-Point Open (OGL), plus deprivation scores attached to each postcode.

**Never republished:**
- Raw EPC addresses, or any EPC record. Holders can opt out, and Royal Mail address
  conditions forbid reuse such as marketing. The pipeline reads EPC files locally only.
- The ONS postcode lookup file itself, or any postcode directory product. We publish
  scripts that rebuild it from the official download (`fairvalue download`).
- Raw downloads in general. `data/` is git-ignored, and every file is fetched from
  its official URL, which is listed in `configs/base.yaml`.

This project gives information, not financial advice. This file is not legal advice:
check the regulatory position before any commercial use.
