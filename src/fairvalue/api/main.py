"""FastAPI service exposing the fair-value engine, rents, scorecard and optimizer.

Run locally:  uvicorn fairvalue.api.main:app --reload
Docs:         http://localhost:8000/docs  (interactive Swagger UI)

The service object is injected through the `get_svc` dependency, so tests can
swap in a fake service without needing trained artifacts.
"""

from __future__ import annotations

import os

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from fairvalue import ATTRIBUTION, DISCLAIMER, __version__
from fairvalue.api.schemas import (
    OptimizeRequest,
    OptimizeResponse,
    PredictResponse,
    PropertyProfile,
    RentResponse,
)
from fairvalue.service import ServiceError, get_service

app = FastAPI(
    title="fairvalue API",
    version=__version__,
    description=(
        "Fair price bands, area rents, gross yields and a budget-constrained investment optimizer "
        "for the 50 km catchment around Charing Cross. " + DISCLAIMER
    ),
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"])


def get_svc():
    """Dependency: the (cached) service built from the artifacts directory."""
    path = os.environ.get("FAIRVALUE_ARTIFACTS", "artifacts")
    try:
        return get_service(path)
    except FileNotFoundError as err:
        raise HTTPException(status_code=503, detail=f"No trained artifacts in {path!r}; run the pipeline first.") from err


def _user_error(err: Exception) -> HTTPException:
    return HTTPException(status_code=422, detail=str(err))


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@app.get("/info")
def info(svc=Depends(get_svc)) -> dict:
    data = svc.info()
    data.setdefault("attribution", ATTRIBUTION)
    data.setdefault("disclaimer", DISCLAIMER)
    return data


@app.post("/predict", response_model=PredictResponse)
def predict(profile: PropertyProfile, svc=Depends(get_svc)) -> dict:
    """Contract 4: property profile in, point estimate and 80%/90% bands out."""
    try:
        return svc.predict(profile.model_dump())
    except (ServiceError, ValueError) as err:  # ValueError: e.g. an unparseable previous_date
        raise _user_error(err) from err


@app.get("/rent", response_model=RentResponse)
def rent(postcode: str | None = Query(None), lad: str | None = Query(None), svc=Depends(get_svc)) -> dict:
    """Area rent quartiles by bedrooms and by property type (local authority level)."""
    if not postcode and not lad:
        raise HTTPException(status_code=422, detail="Provide either `postcode` or `lad`.")
    try:
        return svc.rent(postcode=postcode, lad=lad)
    except ServiceError as err:
        raise _user_error(err) from err


@app.get("/scorecard")
def scorecard(district: str, property_type: str = Query(..., pattern="^[DSTF]$"), svc=Depends(get_svc)) -> dict:
    """Investment scorecard for one postcode district and property type."""
    try:
        return svc.scorecard(district.upper().strip(), property_type)
    except ServiceError as err:
        raise _user_error(err) from err


@app.post("/optimize", response_model=OptimizeResponse)
def optimize(req: OptimizeRequest, svc=Depends(get_svc)) -> dict:
    """Contract 5: budget, types and weights in; ranked options, trade-offs and caveats out."""
    try:
        return svc.optimize(req.to_request())
    except ServiceError as err:
        raise _user_error(err) from err


@app.get("/index")
def index(lad: str, property_type: str = Query(..., pattern="^[DSTF]$"), svc=Depends(get_svc)) -> list[dict]:
    """Monthly local price index (contract 3) for one local authority and property type."""
    series = svc.index_series(lad, property_type)
    if series is None or len(series) == 0:
        raise HTTPException(status_code=404, detail=f"No index for {lad} / {property_type}.")
    return series.to_dict(orient="records")
