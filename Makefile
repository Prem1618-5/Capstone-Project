# One-command workflows. Uses .venv if present, else the active python.
PY := $(if $(wildcard .venv/bin/python),.venv/bin/python,python)
FV := $(PY) -m fairvalue.cli
ARTIFACTS ?= artifacts

.PHONY: help install download demo run export ablate stress benchmark all test lint api app demo-app docker clean

help:  ## List targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

install:  ## Install the package with app + dev extras
	$(PY) -m pip install -e ".[app,dev]"

download:  ## Fetch all official sources into data/raw (~6 GB, PPD 1995-2026)
	$(FV) download

demo:  ## Offline demo: synthetic data -> pipeline -> ablations (~30 s)
	$(FV) all --config synthetic

run:  ## Real data: clean, features, evaluate, production model, artifacts (~45-60 min)
	$(FV) run --config base

export:  ## Real data: production model + artifacts only (reuses the saved evaluation)
	$(FV) export --config base

ablate:  ## Real data: ablation study -> reports/ablation_report.md (~1.5-2 h)
	$(FV) ablate --config base

stress:  ## Stretch: rate-shock stress test -> reports/stress_test.md
	$(FV) stress --config base

benchmark:  ## Stretch: open benchmark dataset (sector-level, no addresses)
	$(FV) benchmark --config base

all: download run ablate  ## Everything on real data

test:  ## Unit, leakage and API tests (synthetic data)
	$(PY) -m pytest -q

lint:  ## Static checks
	$(PY) -m ruff check .

api:  ## FastAPI service on :8000 (docs at /docs)
	FAIRVALUE_ARTIFACTS=$(ARTIFACTS) $(PY) -m uvicorn fairvalue.api.main:app --port 8000

app:  ## Streamlit web demo on :8501 (real artifacts)
	FAIRVALUE_ARTIFACTS=$(ARTIFACTS) $(PY) -m streamlit run app/streamlit_app.py

demo-app:  ## Streamlit web demo on the synthetic artifacts (run `make demo` first)
	FAIRVALUE_ARTIFACTS=data/synthetic/artifacts $(PY) -m streamlit run app/streamlit_app.py

docker:  ## Build and start app + API containers
	docker compose up --build

clean:  ## Remove caches and synthetic outputs (keeps raw downloads)
	rm -rf data/synthetic data/interim .pytest_cache .ruff_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
