# fairvalue: Real Estate Price Prediction and Investment Optimization

**A data-centric AI system for fair property prices, rents and investment options within 50 km of central London.**
CSE-439 Capstone.

It answers *"What is a fair price or rent here, and is this a sensible investment?"* using only official UK open
data (HM Land Registry, ONS, OS, MHCLG). Instead of one opaque number it gives:
- a **fair price band** with calibrated 80% and 90% intervals;
- an **area rent range** and a **gross yield range**;
- a **budget-constrained ranking** of best-value areas, with transparent trade-offs.

The research question is data-centric: **do data decisions (cleaning, joins, outliers, features) move accuracy more
than the choice of model?** A nine-part ablation study measures it.

> Decision support, not financial advice. Yields are gross; rents are area-level; see [Limitations](#limitations).

---

## SDG alignment

| SDG | How this system serves it |
|---|---|
| **8 Decent Work and Economic Growth** | Free, open price and yield estimates let small landlords, first-time buyers and renters bargain on equal terms with paid tools. |
| **9 Industry, Innovation and Infrastructure** | An open, reproducible, provenance-logged AI pipeline over public registries that others can audit and reuse. |
| **11 Sustainable Cities and Communities** | Catchment-wide comparison of price, rent, growth and deprivation helps people find affordable areas across London's commuter belt. |

## What it does (mapped to the proposal)

| Proposal feature | Where | Notes |
|---|---|---|
| Fair price band (calibrated intervals) | `models/`, app "Fair price" | LightGBM on index-adjusted log price + split-conformal 80/90% bands |
| Quote check (optional feature, included) | `service.quote_check` | Shows where an asking price sits against the band |
| Fair rent range | `invest/rent.py` | ONS quartiles by bedrooms and by property type, uplifted to the latest month |
| Gross yield range | `invest/scorecard.py` | Rent quartiles divided by the fair price band |
| Investment scorecard | `invest/scorecard.py` | Appreciation, volatility, yield, deprivation; land value as a context note only |
| Budget-constrained optimizer | `invest/optimizer.py` | Weighted sum, Pareto flag, robustness, **ILP portfolio mode** (`scipy.milp`) |
| Data-centric ablation study | `evaluation/ablation.py` | 9 data decisions vs model family, paired-bootstrap CIs |
| Provenance logs | `provenance.py` | Every drop has a reason code; raw rows = kept + dropped is asserted |
| API + web demo | `api/main.py`, `app/streamlit_app.py` | FastAPI + Streamlit, Docker |

## Architecture

```mermaid
flowchart LR
  subgraph S[Official sources]
    PPD[HMLR Price Paid]
    CP[OS Code-Point Open]
    LK[ONS postcode lookup]
    IMD[IoD 2025]
    RENT[ONS PRMS + PIPR]
    EPC[(EPC - optional)]
  end
  subgraph P[Data pipeline]
    CL[cleaning.py]
    FE[features.py]
    EM[epc_match.py]
  end
  subgraph M[Models]
    IX[price_index.py]
    GB[LightGBM rungs A-C]
    CF[conformal.py rung D]
  end
  subgraph V[Service layer]
    SV[service.py]
    INV[invest/ rent, scorecard, optimizer]
  end
  S --> CL -->|1 clean_sales| FE
  EPC --> EM --> FE
  CL --> IX -->|3 area_index| FE
  FE -->|2 model_features| GB --> CF -->|4 predict interface| SV
  IX --> INV
  RENT --> INV -->|5 scorecard / optimizer| SV
  SV --> API[FastAPI]
  SV --> APP[Streamlit app]
```

Each numbered arrow is a written **data contract**. Details: [docs/architecture.md](docs/architecture.md).

## Quickstart

```bash
python -m venv .venv && . .venv/bin/activate
make install
```

**(a) Offline demo in about 2 minutes.** Uses a synthetic dataset written in the exact official file formats:
```bash
make demo        # synthetic data -> pipeline -> ablations (~30 s)
make demo-app    # open http://localhost:8501
```

**(b) Real data.** Needs about 2.5 GB to download; times are on a 4-core laptop:
```bash
make download    # HMLR, Code-Point, ONS lookup, IoD 2025, ONS rents, land values
make run         # clean -> features -> evaluate -> production model -> artifacts/ (~30 min)
make ablate      # ablation study -> reports/ablation_report.md (~1-1.5 h)
make app         # web demo on the real artifacts
make api         # REST API on :8000 (interactive docs at /docs)
```

**(c) Docker.** Serves the committed `artifacts/`:
```bash
docker compose up --build     # UI :8501, API :8000
```

**CLI.** `fairvalue download | synthetic | run | ablate | stress | benchmark | all [--config base|synthetic] [--set key=value ...]`.
`stress` runs the rate-shock stress test (stretch goal, writes `reports/stress_test.md`). `benchmark` exports the open
benchmark table (stretch goal, sector level, no addresses).
Every data decision lives in `configs/base.yaml`, so any of them can be changed from the command line:
```bash
fairvalue run --set cleaning.outlier_rule=none catchment.radius_km=40
fairvalue ablate --only 2,7,M      # run selected ablations only
```

## Results

<!-- RESULTS -->
TODO(parent): headline table on the out-of-time test period (Aug 2025 – Jul 2026) comparing:
- area-median baseline;
- linear baseline;
- the final model, with MdAPE, ±10%, ±20%, 80/90% coverage and width.

Also add the ablation summary (largest |ΔMdAPE| per decision vs model family) and a link to the reports.
<!-- /RESULTS -->

Full reports: [`reports/evaluation.md`](reports/evaluation.md), [`reports/ablation_report.md`](reports/ablation_report.md),
[`reports/provenance.md`](reports/provenance.md). Cards: [data card](docs/data_card.md), [model card](docs/model_card.md).

## Repository layout

```
configs/            base.yaml (real data, every decision), synthetic.yaml (offline demo)
src/fairvalue/
  data/             sources (readers + download), geo, cleaning, epc_match, features, synthetic
  models/           price_index (rung B), estimators (baselines, LightGBM), conformal (rung D), fairvalue_model
  evaluation/       metrics, harness (segment tables), ablation (study + report)
  invest/           rent, scorecard, optimizer (ILP portfolio)
  api/              schemas (contracts 4 and 5), main (FastAPI)
  service.py        single entry point used by the API and the app
  pipeline.py       one-command pipeline + artifact export
  provenance.py     reason-coded drop log with balance check
  cli.py            `fairvalue` command
app/                Streamlit web demo
tests/              leakage, pipeline, EPC matching, conformal, index, invest, API
docs/               architecture, data card, model card, learning guide, deployment, team workflow
reports/            generated evaluation, ablation and provenance reports
artifacts/          trained model + derived tables the app serves
```

## Learn from this project

New to some of the ideas (conformal intervals, leakage, shrinkage, ILP)? Start with
[docs/learning_guide.md](docs/learning_guide.md). Each topic is a short *What / Why / Where in the code* note, and the
guide ends with exercises. To see how the six team workstreams map onto the code, read
[docs/team_workflow.md](docs/team_workflow.md).

## Limitations

- **No property size in this build.** EPC bulk data needs a personal sign-in, so floor area and energy rating are
  absent unless you add EPC files to `data/raw/epc/`. The matcher and the EPC ablations are ready for them.
- **No lease length** in open data. Short leases can cut a flat's value sharply.
- **Rents are area-level** (local authority) and not quality-adjusted. **Yields are gross**: no costs, voids, tax or
  financing.
- **Past growth is not a forecast.** Intervals are calibrated on recent data; a sudden market shock can break them.
- Flats, detached houses and homes over £2m are the hardest segments (see the segment tables).
- The optimizer ranks **areas and property profiles**, not listings. Open data contains no listings.

## Attribution

Contains HM Land Registry data © Crown copyright and database right 2026, licensed under the Open Government
Licence v3.0. Contains OS data © Crown copyright and database right 2026. Contains Royal Mail data © Royal Mail
copyright and database right 2026. Contains National Statistics data © Crown copyright and database right 2026.
English Indices of Deprivation 2025 (MHCLG, OGL v3.0). See [NOTICE.md](NOTICE.md).

Code: MIT ([LICENSE](LICENSE)).
