# Deployment

The app and API need only the code plus a trained **`artifacts/`** directory, which is about tens of MB. Raw data is
never deployed. Point the services at the artifacts with `FAIRVALUE_ARTIFACTS` (default `artifacts`).

## Local

```bash
make app        # Streamlit UI  -> http://localhost:8501
make api        # FastAPI       -> http://localhost:8000/docs
make demo-app   # UI on the synthetic artifacts (after `make demo`)
```

## Docker

```bash
docker build -t fairvalue .
docker run -p 8501:8501 fairvalue                         # UI
docker run -p 8000:8000 fairvalue uvicorn fairvalue.api.main:app --host 0.0.0.0 --port 8000
docker compose up --build                                  # both; mounts ./artifacts read-only
```

The image installs `.[app]`, copies `src/`, `app/`, `configs/` and `artifacts/`, runs as a non-root user, and has a
health check. `data/` and `reports/` are excluded (see `.dockerignore`).

## Hosting options (free tiers)

| Option | How | Notes |
|---|---|---|
| **Streamlit Community Cloud** | New app → this repo → main file `app/streamlit_app.py` | Add a one-line `requirements.txt` containing `.[app]` so the package installs; artifacts must be committed |
| **Render** | New Web Service → Docker → this repo; set `PORT` (Render injects it) | One service for the UI; add a second with the uvicorn command for the API |
| **Hugging Face Spaces** | Space type "Docker" → push this repo | Set the app port to 8501 in the Space settings |

In every case the committed `artifacts/` must be present. If they are missing, the UI shows "No trained artifacts
found" and the API returns 503.

## API examples

```bash
# Fair price band (contract 4)
curl -s -X POST localhost:8000/predict -H 'Content-Type: application/json' -d '{
  "postcode": "SW11 6AA", "property_type": "T", "tenure": "F", "new_build": false,
  "previous_price": 650000, "previous_date": "2018-05", "asking_price": 900000
}'

# Investment optimizer (contract 5): best-value areas under £450k, plus a 3-area portfolio under £1.2m
curl -s -X POST localhost:8000/optimize -H 'Content-Type: application/json' -d '{
  "budget": 450000, "property_types": ["F", "T"],
  "weights": {"appreciation": 1, "yield": 2, "neighbourhood": 1, "stability": 1},
  "max_distance_km": 40, "conservative": true, "n_results": 10,
  "portfolio_budget": 1200000, "portfolio_size": 3, "max_per_lad": 1
}'

# Area rents, scorecard and local index
curl -s 'localhost:8000/rent?postcode=SW11%206AA'
curl -s 'localhost:8000/scorecard?district=SW11&property_type=F'
curl -s 'localhost:8000/index?lad=E09000032&property_type=F'
curl -s localhost:8000/info      # metrics, data cut, attribution, disclaimer
```

User errors (for example a postcode outside the catchment, or a malformed `previous_date`) return **HTTP 422** with a
readable message.
