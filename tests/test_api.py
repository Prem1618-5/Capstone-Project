"""API contract tests.

A FakeService stands in for the trained model so these run without artifacts.
If synthetic artifacts exist, one extra test exercises the real service end to end.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from fairvalue.api.main import app, get_svc
from fairvalue.service import ServiceError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SYNTH_ARTIFACTS = PROJECT_ROOT / "data" / "synthetic" / "artifacts"

PREDICTION = {
    "postcode": "SW11 6AA", "sector": "SW11 6", "district": "SW11", "lad": "E09000032", "lad_name": "Wandsworth",
    "valuation_month": "2026-09", "point": 650_000.0, "lo80": 560_000.0, "hi80": 750_000.0,
    "lo90": 530_000.0, "hi90": 800_000.0,
    "drivers": [{"feature": "sector_level", "label": "Recent prices in this postcode sector", "effect_pct": 12.5}],
    "comparables": [{"date": "2026-05-01", "price": 640_000.0, "street": "LAVENDER HILL", "sector": "SW11 6",
                     "property_type": "Flat/maisonette", "tenure": "Leasehold", "new_build": False}],
    "quote_check": None, "warnings": [], "location_precision": "postcode",
}

OPTION = {
    "rank": 1, "district": "CR0", "lad": "E09000008", "lad_name": "Croydon", "property_type": "F",
    "price_mid": 300_000.0, "lo80": 260_000.0, "hi80": 345_000.0, "rent_lq": 1_200.0, "rent_median": 1_400.0,
    "rent_uq": 1_600.0, "yield_low": 0.042, "yield_mid": 0.056, "yield_high": 0.074, "appreciation": 0.02,
    "volatility": 0.05, "growth_1y": 0.01, "imd_decile": 4.5, "neighbourhood_score": 0.4,
    "scores": {"appreciation": 0.5, "yield": 0.8, "neighbourhood": 0.4, "stability": 0.6},
    "contributions": {"appreciation": 0.125, "yield": 0.2, "neighbourhood": 0.1, "stability": 0.15},
    "total_score": 0.575, "robustness": 0.9, "pareto": True, "n_sales_12m": 420, "lat": 51.37, "lon": -0.1,
    "dist_km": 15.2,
}


class FakeService:
    """Returns schema-valid payloads and records the last request it saw."""

    meta = {"metrics": {"mdape": 0.1}, "data_end": "2026-07-31", "serving_month": "2026-09"}

    def __init__(self):
        self.last_request = None

    def info(self):
        return {"meta": self.meta}

    def predict(self, profile):
        if profile["postcode"].upper().startswith("ZZ"):
            raise ServiceError("Postcode ZZ1 1ZZ is not inside the 50 km catchment.")
        return {**PREDICTION, "postcode": profile["postcode"].upper()}

    def rent(self, postcode=None, lad=None):
        return {"lad": lad or "E09000032", "lad_name": "Wandsworth",
                "by_bedroom": [{"category": "2 beds", "lq": 1900.0, "median": 2200.0, "uq": 2600.0}],
                "by_type": [{"category": "Flat/maisonette", "lq": 1800.0, "median": 2100.0, "uq": 2500.0}],
                "period_note": "ONS quartiles uplifted.", "note": "Area-level guide."}

    def scorecard(self, district, property_type):
        if district != "CR0":
            raise ServiceError(f"No scorecard for {district} / {property_type}.")
        return {k: v for k, v in OPTION.items() if k not in ("scores", "contributions")}

    def optimize(self, request):
        self.last_request = request
        return {"options": [OPTION], "portfolio": None, "n_feasible": 1, "weights": request["weights"],
                "check_before_you_decide": ["Check flood risk."], "caveats": ["Not financial advice."]}

    def index_series(self, lad, property_type):
        return pd.DataFrame({"month": ["2026-08", "2026-09"], "index": [130.0, 131.0],
                             "log_index": [13.0, 13.01], "n_window": [400, 410]})


@pytest.fixture
def fake():
    return FakeService()


@pytest.fixture
def client(fake):
    app.dependency_overrides[get_svc] = lambda: fake
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_info_has_disclaimer_and_attribution(client):
    body = client.get("/info").json()
    assert "not financial advice" in body["disclaimer"].lower()
    assert "Land Registry" in body["attribution"]


def test_predict_valid(client):
    r = client.post("/predict", json={"postcode": "sw11 6aa", "property_type": "F", "tenure": "L"})
    assert r.status_code == 200
    body = r.json()
    assert body["lo90"] <= body["lo80"] <= body["point"] <= body["hi80"] <= body["hi90"]
    assert body["drivers"][0]["label"]


def test_predict_rejects_bad_property_type(client):
    r = client.post("/predict", json={"postcode": "SW11 6AA", "property_type": "X"})
    assert r.status_code == 422


def test_predict_service_error_is_422_with_message(client):
    r = client.post("/predict", json={"postcode": "ZZ1 1ZZ", "property_type": "T"})
    assert r.status_code == 422
    assert "catchment" in r.json()["detail"]


def test_rent_requires_postcode_or_lad(client):
    assert client.get("/rent").status_code == 422
    r = client.get("/rent", params={"lad": "E09000032"})
    assert r.status_code == 200 and r.json()["by_bedroom"][0]["median"] == 2200.0


def test_scorecard(client):
    assert client.get("/scorecard", params={"district": "cr0", "property_type": "F"}).status_code == 200
    assert client.get("/scorecard", params={"district": "XX9", "property_type": "F"}).status_code == 422
    assert client.get("/scorecard", params={"district": "CR0", "property_type": "Q"}).status_code == 422


def test_optimize_passes_weights_with_yield_alias(client, fake):
    payload = {"budget": 400_000, "property_types": ["F", "T"],
               "weights": {"appreciation": 2, "yield": 1, "neighbourhood": 1, "stability": 0}}
    r = client.post("/optimize", json=payload)
    assert r.status_code == 200
    assert r.json()["options"][0]["rank"] == 1
    assert fake.last_request["weights"]["yield"] == 1
    assert fake.last_request["budget"] == 400_000


def test_optimize_rejects_non_positive_budget(client):
    assert client.post("/optimize", json={"budget": 0}).status_code == 422


def test_index(client):
    r = client.get("/index", params={"lad": "E09000032", "property_type": "F"})
    assert r.status_code == 200 and len(r.json()) == 2


@pytest.mark.skipif(not (SYNTH_ARTIFACTS / "meta.json").exists(), reason="synthetic artifacts not built")
def test_predict_against_real_service_on_synthetic_artifacts():
    from fairvalue.service import FairValueService

    svc = FairValueService(SYNTH_ARTIFACTS)
    postcode = pd.read_parquet(SYNTH_ARTIFACTS / "geo_postcodes.parquet")["postcode"].iloc[0]
    app.dependency_overrides[get_svc] = lambda: svc
    try:
        r = TestClient(app).post("/predict", json={"postcode": postcode, "property_type": "T"})
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["lo90"] <= body["point"] <= body["hi90"]
