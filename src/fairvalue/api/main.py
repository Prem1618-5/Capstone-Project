"""FastAPI service exposing the fair-value engine, rents, scorecard and optimizer.

Run locally:  uvicorn fairvalue.api.main:app --reload
Docs:         http://localhost:8000/docs  (interactive Swagger UI)

The service object is injected through the `get_svc` dependency, so tests can
swap in a fake service without needing trained artifacts.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from fairvalue import ATTRIBUTION, DISCLAIMER, __version__
from fairvalue.api.schemas import (
    AreasResponse,
    LocationSuggestion,
    MLDiagnosticsResponse,
    OptimizeRequest,
    OptimizeResponse,
    PredictResponse,
    PropertyProfile,
    RentResponse,
)
from fairvalue.service import ServiceError, get_service

_RESERVED_API_PREFIXES = frozenset({
    "docs",
    "redoc",
    "openapi.json",
    "health",
    "info",
    "predict",
    "rent",
    "scorecard",
    "optimize",
    "index",
    "areas",
    "locations",
    "ml",
})

router = APIRouter()


def get_svc():
    """Dependency: the (cached) service built from the artifacts directory."""
    path = os.environ.get("FAIRVALUE_ARTIFACTS", "artifacts")
    try:
        return get_service(path)
    except FileNotFoundError as err:
        raise HTTPException(status_code=503, detail=f"No trained artifacts in {path!r}; run the pipeline first.") from err


def _user_error(err: Exception) -> HTTPException:
    return HTTPException(status_code=422, detail=str(err))


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "version": __version__}


@router.get("/info")
def info(svc=Depends(get_svc)) -> dict:
    data = svc.info()
    data.setdefault("attribution", ATTRIBUTION)
    data.setdefault("disclaimer", DISCLAIMER)
    return data


@router.post("/predict", response_model=PredictResponse)
def predict(profile: PropertyProfile, svc=Depends(get_svc)) -> dict:
    """Contract 4: property profile in, point estimate and 80%/90% bands out."""
    try:
        return svc.predict(profile.model_dump())
    except (ServiceError, ValueError) as err:  # ValueError: e.g. an unparseable previous_date
        raise _user_error(err) from err


@router.get("/rent", response_model=RentResponse)
def rent(postcode: str | None = Query(None), lad: str | None = Query(None), svc=Depends(get_svc)) -> dict:
    """Area rent quartiles by bedrooms and by property type (local authority level)."""
    if not postcode and not lad:
        raise HTTPException(status_code=422, detail="Provide either `postcode` or `lad`.")
    try:
        return svc.rent(postcode=postcode, lad=lad)
    except ServiceError as err:
        raise _user_error(err) from err


@router.get("/scorecard")
def scorecard(district: str, property_type: str = Query(..., pattern="^[DSTF]$"), svc=Depends(get_svc)) -> dict:
    """Investment scorecard for one postcode district and property type."""
    try:
        return svc.scorecard(district.upper().strip(), property_type)
    except ServiceError as err:
        raise _user_error(err) from err


@router.post("/optimize", response_model=OptimizeResponse)
def optimize(req: OptimizeRequest, svc=Depends(get_svc)) -> dict:
    """Contract 5: budget, types and weights in; ranked options, trade-offs and caveats out."""
    try:
        return svc.optimize(req.to_request())
    except ServiceError as err:
        raise _user_error(err) from err


@router.get("/index")
def index(lad: str, property_type: str = Query(..., pattern="^[DSTF]$"), svc=Depends(get_svc)) -> list[dict]:
    """Monthly local price index (contract 3) for one local authority and property type."""
    series = svc.index_series(lad, property_type)
    if series is None or len(series) == 0:
        raise HTTPException(status_code=404, detail=f"No index for {lad} / {property_type}.")
    return series.to_dict(orient="records")


@router.get("/areas", response_model=AreasResponse)
def areas(svc=Depends(get_svc)) -> dict:
    """Boroughs, district scorecard rows and curated sample postcodes."""
    return svc.list_areas()


@router.get("/locations/search", response_model=list[LocationSuggestion])
def locations_search(
    q: str = Query("", min_length=0),
    limit: int = Query(8, ge=1, le=50),
    svc=Depends(get_svc),
) -> list[dict]:
    """Autocomplete search across postcodes, postcode districts and boroughs."""
    return svc.search_locations(q, limit=limit)


@router.get("/ml/diagnostics", response_model=MLDiagnosticsResponse)
def ml_diagnostics(svc=Depends(get_svc)) -> dict:
    """Model metadata, conformal calibrator, feature importance and evaluation report blobs."""
    return svc.ml_diagnostics()


def mount_frontend(target_app: FastAPI, dist_dir: str | Path | None = None) -> bool:
    """Mount built SPA assets and catch-all fallback when `dist/index.html` exists."""
    raw_dist = dist_dir if dist_dir is not None else os.environ.get("FAIRVALUE_FRONTEND_DIST", "frontend/dist")
    dist_path = Path(raw_dist)
    if not dist_path.is_dir():
        return False
    dist_resolved = dist_path.resolve()
    index_file = dist_resolved / "index.html"
    if not index_file.is_file():
        return False

    assets_dir = dist_resolved / "assets"
    if assets_dir.is_dir():
        target_app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @target_app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        rel = full_path.lstrip("/")
        head = rel.split("/", 1)[0]
        if head in _RESERVED_API_PREFIXES:
            raise HTTPException(status_code=404, detail="Not Found")
        if rel:
            try:
                candidate = (dist_resolved / rel).resolve()
            except (OSError, ValueError):
                candidate = None
            if (
                candidate is not None
                and candidate != dist_resolved
                and candidate.is_relative_to(dist_resolved)
                and candidate.is_file()
            ):
                return FileResponse(candidate)
        return FileResponse(index_file)

    return True


def create_app(frontend_dist: str | Path | None = None) -> FastAPI:
    application = FastAPI(
        title="fairvalue API",
        version=__version__,
        description=(
            "Fair price bands, area rents, gross yields and a budget-constrained investment optimizer "
            "for the 50 km catchment around Charing Cross. " + DISCLAIMER
        ),
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    application.include_router(router)
    mount_frontend(application, frontend_dist)
    return application


app = create_app()
