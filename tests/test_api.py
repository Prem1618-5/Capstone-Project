"""API contract tests.

A FakeService stands in for the trained model so these run without artifacts.
If synthetic artifacts exist, one extra test exercises the real service end to end.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from fairvalue.api.main import app, create_app, get_svc
from fairvalue.service import FairValueService, ServiceError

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

    def list_areas(self):
        return {
            "boroughs": [{"lad": "E09000008", "lad_name": "Croydon"},
                         {"lad": "E09000032", "lad_name": "Wandsworth"}],
            "districts": [{
                "district": "CR0", "lad": "E09000008", "lad_name": "Croydon",
                "property_type": "F", "property_type_name": "Flat/maisonette",
                "price_mid": 300_000.0, "lo80": 260_000.0, "hi80": 345_000.0,
                "lo90": 240_000.0, "hi90": 370_000.0,
                "rent_lq": 1_200.0, "rent_median": 1_400.0, "rent_uq": 1_600.0,
                "yield_low": 0.042, "yield_mid": 0.056, "yield_high": 0.074,
                "appreciation": 0.02, "volatility": 0.05, "growth_1y": 0.01,
                "imd_decile": 4.5, "neighbourhood_score": 0.4, "n_sales_12m": 420,
                "lat": 51.37, "lon": -0.1, "dist_km": 15.2,
                "land_value_note": "Context only",
            }],
            "sample_postcodes": [{
                "postcode": "SW11 6AA", "district": "SW11", "lad": "E09000032",
                "lad_name": "Wandsworth", "suggested_type": "F", "label": "SW11 6AA · Wandsworth",
            }],
        }

    def search_locations(self, query, limit=8):
        q = (query or "").strip().lower()
        if not q:
            return []
        items = [
            {"kind": "district", "value": "SW11", "label": "SW11 · Wandsworth",
             "district": "SW11", "lad": "E09000032", "lad_name": "Wandsworth"},
            {"kind": "postcode", "value": "SW11 6AA", "label": "SW11 6AA · Wandsworth",
             "district": "SW11", "lad": "E09000032", "lad_name": "Wandsworth"},
            {"kind": "borough", "value": "E09000008", "label": "Croydon",
             "district": None, "lad": "E09000008", "lad_name": "Croydon"},
        ]
        matched = [
            item for item in items
            if q in item["value"].lower() or q in (item["lad_name"] or "").lower()
        ]
        return matched[:limit]

    def ml_diagnostics(self, reports_dir=None):
        return {
            "meta": self.meta,
            "conformal": {"levels": [0.8, 0.9], "method": "normalized", "global_q": {"0.8": 2.4}},
            "feature_importance": [
                {"feature": "sector_level", "label": "Recent prices in this postcode sector", "gain_share": 0.45},
            ],
            "evaluation": {"Fair-value engine": {"metrics": {"mdape": 0.1}}},
            "ablation_summary": None,
            "stress_test": None,
            "provenance": None,
            "baseline_v1_snapshot": None,
            "before_after_md": "# Comparison\n",
        }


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


def test_areas(client):
    r = client.get("/areas")
    assert r.status_code == 200
    body = r.json()
    assert [b["lad"] for b in body["boroughs"]] == ["E09000008", "E09000032"]
    assert body["districts"][0]["property_type_name"] == "Flat/maisonette"
    assert body["sample_postcodes"][0]["postcode"] == "SW11 6AA"


def test_locations_search(client):
    assert client.get("/locations/search").json() == []
    assert client.get("/locations/search", params={"q": "   "}).json() == []
    r = client.get("/locations/search", params={"q": "sw11", "limit": 1})
    assert r.status_code == 200
    body = r.json()
    assert len(body) == 1
    assert body[0]["kind"] in {"postcode", "district", "borough"}
    assert client.get("/locations/search", params={"q": "sw11", "limit": 0}).status_code == 422


def test_ml_diagnostics(client):
    r = client.get("/ml/diagnostics")
    assert r.status_code == 200
    body = r.json()
    assert body["meta"]["serving_month"] == "2026-09"
    assert body["feature_importance"][0]["feature"] == "sector_level"
    assert body["ablation_summary"] is None
    assert body["before_after_md"] == "# Comparison\n"


def test_openapi_schema_valid(client):
    r = client.get("/openapi.json")
    assert r.status_code == 200
    schema = r.json()
    paths = schema["paths"]
    for endpoint in ("/health", "/info", "/predict", "/rent", "/scorecard", "/optimize",
                     "/index", "/areas", "/locations/search", "/ml/diagnostics"):
        assert endpoint in paths
    assert "/{full_path}" not in paths


def _make_minimal_service(tmp_path: Path, geo_df: pd.DataFrame, scorecard_df: pd.DataFrame) -> FairValueService:
    svc = FairValueService.__new__(FairValueService)
    svc.dir = tmp_path / "artifacts"
    svc.dir.mkdir(parents=True, exist_ok=True)
    svc.meta = {"serving_month": "2026-09", "metrics": {"mdape": 0.09}}
    svc.cfg = {}
    svc.geo = geo_df.set_index("postcode")
    svc.scorecard_df = scorecard_df

    class FakeEstimator:
        def feature_importance(self):
            return pd.Series({"sector_level": 0.6, "custom_feat": 0.4})

    class FakeCalibrator:
        def to_dict(self):
            return {
                "levels": np.array([0.8, 0.9]),
                "method": "normalized",
                "global_q": {"0.8": np.float32(2.4), "0.9": float("nan")},
                "count": np.int64(100),
            }

    svc.model = SimpleNamespace(estimator=FakeEstimator(), calibrator=FakeCalibrator())
    return svc


def test_service_list_areas_fallback_and_search(tmp_path):
    geo = pd.DataFrame({
        "postcode": ["ZA1 1AA", "ZA1 1AB", "ZB2 1AA", "ZC3 1AA", "ZD4 1AA", "SW11 6AA", "SW11 6AB"],
        "sector": ["ZA1 1", "ZA1 1", "ZB2 1", "ZC3 1", "ZD4 1", "SW11 6", "SW11 6"],
        "district": ["ZA1", "ZA1", "ZB2", "ZC3", "ZD4", "SW11", "SW11"],
        "lad": ["L01", "L01", "L02", "L03", "L04", "E09000032", "E09000032"],
        "lad_name": ["Alpha", "Alpha", "Beta", "Gamma", "Delta", "Wandsworth", "Wandsworth"],
        "dist_km": [5.0, 5.1, 10.0, 15.0, 20.0, 4.0, 4.1],
        "terminated": [False, False, False, False, False, True, False],
    })
    scorecard = pd.DataFrame({
        "district": ["ZA1", "SW11"],
        "lad": ["L01", "E09000032"],
        "lad_name": ["Alpha", "Wandsworth"],
        "property_type": ["T", "F"],
        "price_mid": [np.float32(450_000.0), float("nan")],
        "lo80": [400_000.0, 500_000.0],
        "hi80": [500_000.0, 650_000.0],
        "lo90": [380_000.0, 480_000.0],
        "hi90": [520_000.0, 680_000.0],
        "rent_lq": [1500.0, 1900.0],
        "rent_median": [1700.0, 2100.0],
        "rent_uq": [1900.0, 2400.0],
        "yield_low": [0.04, 0.04],
        "yield_mid": [0.045, 0.045],
        "yield_high": [0.05, 0.05],
        "appreciation": [0.03, 0.02],
        "volatility": [0.05, 0.06],
        "growth_1y": [0.02, 0.01],
        "imd_decile": [6.0, 7.0],
        "neighbourhood_score": [0.6, 0.7],
        "n_sales_12m": [np.int64(120), np.int64(400)],
        "lat": [51.5, 51.46],
        "lon": [-0.1, -0.16],
        "dist_km": [5.0, 4.0],
        "land_value_note": ["Note", None],
    })
    svc = _make_minimal_service(tmp_path, geo, scorecard)

    areas = svc.list_areas()
    assert [b["lad_name"] for b in areas["boroughs"]] == ["Alpha", "Wandsworth"]
    assert areas["districts"][0]["property_type_name"] == "Terraced"
    assert areas["districts"][1]["price_mid"] is None
    assert isinstance(areas["districts"][0]["n_sales_12m"], int)
    # Only 1 preferred candidate ("SW11 6AA") matches -> fills up to 6 from diverse boroughs
    assert len(areas["sample_postcodes"]) >= 5
    assert areas["sample_postcodes"][0]["postcode"] == "SW11 6AA"
    assert len({s["lad"] for s in areas["sample_postcodes"]}) >= 5

    # Search tests: empty, borough, district, compact/spaced postcode, live-first ordering
    assert svc.search_locations("") == []
    assert svc.search_locations("   ") == []
    borough_hits = svc.search_locations("wands")
    assert borough_hits[0]["kind"] == "borough" and borough_hits[0]["value"] == "E09000032"

    pc_hits = svc.search_locations("sw116")
    assert [h["value"] for h in pc_hits] == ["SW11 6AB", "SW11 6AA"]  # live before terminated
    assert svc.search_locations("SW11 6", limit=1)[0]["value"] == "SW11 6AB"

    dist_hits = svc.search_locations("sw11", limit=3)
    assert dist_hits[0]["kind"] == "district" and dist_hits[0]["value"] == "SW11"
    assert len(dist_hits) == 3


def test_service_ml_diagnostics_missing_and_present_reports(tmp_path):
    geo = pd.DataFrame({
        "postcode": ["SW11 6AA"], "sector": ["SW11 6"], "district": ["SW11"],
        "lad": ["E09000032"], "lad_name": ["Wandsworth"],
    })
    svc = _make_minimal_service(tmp_path, geo, pd.DataFrame())

    # Missing reports directory -> returns None for optional blobs cleanly
    diag_empty = svc.ml_diagnostics(reports_dir=tmp_path / "missing_reports")
    assert diag_empty["evaluation"] is None
    assert diag_empty["before_after_md"] is None
    assert diag_empty["conformal"]["levels"] == [0.8, 0.9]
    assert diag_empty["conformal"]["global_q"]["0.9"] is None
    assert diag_empty["conformal"]["count"] == 100
    assert diag_empty["feature_importance"] == [
        {"feature": "sector_level", "label": "Recent prices in this postcode sector", "gain_share": 0.6},
        {"feature": "custom_feat", "label": "custom_feat", "gain_share": 0.4},
    ]

    # Present reports in sibling directory
    rep = tmp_path / "reports"
    rep.mkdir()
    (rep / "evaluation.json").write_text('{"model": {"mdape": 0.09}}', encoding="utf-8")
    (rep / "before_after_comparison.md").write_text("# Summary", encoding="utf-8")
    diag_present = svc.ml_diagnostics()
    assert diag_present["evaluation"] == {"model": {"mdape": 0.09}}
    assert diag_present["ablation_summary"] is None
    assert diag_present["before_after_md"] == "# Summary"


def test_spa_static_serving_and_traversal_guard(tmp_path, fake):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>SPA_INDEX</html>", encoding="utf-8")
    (dist / "favicon.ico").write_text("ICON", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("TOP_SECRET", encoding="utf-8")

    spa_app = create_app(frontend_dist=dist)
    spa_app.dependency_overrides[get_svc] = lambda: fake
    c = TestClient(spa_app)

    assert c.get("/").text == "<html>SPA_INDEX</html>"
    assert c.get("/explorer/CR0").text == "<html>SPA_INDEX</html>"
    assert c.get("/assets/app.js").text == "console.log('ok');"
    assert c.get("/favicon.ico").text == "ICON"

    # Path traversal must never leak files outside dist
    for evil in ("/../secret.txt", "/..%2Fsecret.txt", "/assets/../../secret.txt"):
        res = c.get(evil)
        assert "TOP_SECRET" not in res.text

    # API & OpenAPI routes stay intact and reserved prefixes are not intercepted by index.html
    assert c.get("/health").json()["status"] == "ok"
    assert c.get("/areas").status_code == 200
    assert c.get("/openapi.json").status_code == 200
    assert "/{full_path}" not in c.get("/openapi.json").json()["paths"]
    assert c.get("/ml/nonexistent").status_code == 404
    assert c.get("/predict").status_code == 404
