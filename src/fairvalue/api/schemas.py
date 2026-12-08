"""Written contracts between the service layer and its clients (API and web app).

Contract 4 (predict):   PropertyProfile  -> PredictResponse
Contract 5 (optimizer): OptimizeRequest  -> OptimizeResponse
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class PropertyProfile(BaseModel):
    postcode: str = Field(..., examples=["SW11 6AA"], description="Full postcode inside the 50 km catchment")
    property_type: Literal["D", "S", "T", "F"] = Field(..., description="Detached, Semi, Terraced, Flat")
    tenure: Literal["F", "L"] = Field("F", description="Freehold or Leasehold")
    new_build: bool = False
    previous_price: float | None = Field(None, gt=0, description="Last registered sale price, if known")
    previous_date: str | None = Field(None, pattern=r"^\d{4}-\d{2}$", description="Month of the last sale, YYYY-MM")
    floor_area: float | None = Field(None, gt=0, description="m², only used when the model has EPC features")
    asking_price: float | None = Field(None, gt=0, description="Optional quote check")


class Driver(BaseModel):
    feature: str
    label: str
    effect_pct: float  # approximate % effect on the fair price (TreeSHAP, log scale)


class Comparable(BaseModel):
    date: str
    price: float
    street: str | None
    sector: str
    property_type: str
    tenure: str
    new_build: bool


class QuoteCheck(BaseModel):
    asking_price: float
    vs_point_pct: float
    position: str  # e.g. "above the 90% band"
    message: str


class PredictResponse(BaseModel):
    postcode: str
    sector: str
    district: str
    lad: str
    lad_name: str
    valuation_month: str
    point: float
    lo80: float
    hi80: float
    lo90: float
    hi90: float
    drivers: list[Driver] = []
    comparables: list[Comparable] = []
    quote_check: QuoteCheck | None = None
    warnings: list[str] = []
    location_precision: str = "postcode"  # or "sector_centroid"


class RentRow(BaseModel):
    category: str
    lq: float | None
    median: float | None
    uq: float | None


class RentResponse(BaseModel):
    lad: str
    lad_name: str
    by_bedroom: list[RentRow]
    by_type: list[RentRow]
    period_note: str
    note: str


class Weights(BaseModel):
    appreciation: float = 1.0
    yield_: float = Field(1.0, alias="yield")
    neighbourhood: float = 1.0
    stability: float = 1.0

    model_config = {"populate_by_name": True}


class OptimizeRequest(BaseModel):
    budget: float = Field(..., gt=0)
    property_types: list[Literal["D", "S", "T", "F"]] = ["D", "S", "T", "F"]
    weights: Weights = Weights()
    max_distance_km: float = 50
    min_imd_decile: float | None = None
    conservative: bool = True
    n_results: int = Field(10, ge=1, le=50)
    min_sales: int = 10
    portfolio_budget: float | None = None
    portfolio_size: int = 3
    max_per_lad: int = 1

    def to_request(self) -> dict:
        d = self.model_dump()
        d["weights"] = self.weights.model_dump(by_alias=True)
        return d


class OptimizeResponse(BaseModel):
    """Mirrors fairvalue.invest.optimizer.optimize output; options are kept as dicts."""

    options: list[dict]
    portfolio: dict | None = None
    n_feasible: int
    weights: dict
    check_before_you_decide: list[str]
    caveats: list[str]


class BoroughItem(BaseModel):
    lad: str
    lad_name: str


class DistrictSummary(BaseModel):
    district: str
    lad: str
    lad_name: str
    property_type: str
    property_type_name: str
    price_mid: float | None = None
    lo80: float | None = None
    hi80: float | None = None
    lo90: float | None = None
    hi90: float | None = None
    rent_lq: float | None = None
    rent_median: float | None = None
    rent_uq: float | None = None
    yield_low: float | None = None
    yield_mid: float | None = None
    yield_high: float | None = None
    appreciation: float | None = None
    volatility: float | None = None
    growth_1y: float | None = None
    imd_decile: float | None = None
    neighbourhood_score: float | None = None
    n_sales_12m: int | None = None
    lat: float | None = None
    lon: float | None = None
    dist_km: float | None = None
    land_value_note: str | None = None


class SamplePostcode(BaseModel):
    postcode: str
    district: str
    lad: str
    lad_name: str
    suggested_type: str
    label: str


class AreasResponse(BaseModel):
    boroughs: list[BoroughItem] = []
    districts: list[DistrictSummary] = []
    sample_postcodes: list[SamplePostcode] = []


class LocationSuggestion(BaseModel):
    kind: Literal["postcode", "district", "borough"]
    value: str
    label: str
    district: str | None = None
    lad: str | None = None
    lad_name: str | None = None


class FeatureImportanceItem(BaseModel):
    feature: str
    label: str
    gain_share: float


class MLDiagnosticsResponse(BaseModel):
    meta: dict[str, Any] = {}
    conformal: dict[str, Any] | None = None
    feature_importance: list[FeatureImportanceItem] = []
    evaluation: dict[str, Any] | None = None
    ablation_summary: dict[str, Any] | None = None
    stress_test: dict[str, Any] | None = None
    provenance: dict[str, Any] | None = None
    baseline_v1_snapshot: dict[str, Any] | None = None
    before_after_md: str | None = None
