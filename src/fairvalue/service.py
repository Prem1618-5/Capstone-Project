"""Service layer: everything the API and the web app need, loaded from `artifacts/`.

Artifact layout (written by fairvalue.pipeline.export_artifacts):

    artifacts/
      model/                    LightGBM model + conformal quantiles (FairValueModel.save)
      meta.json                 data cut, serving month, headline metrics, attribution
      geo_postcodes.parquet     postcode -> coordinates, LAD, deprivation (inside 50 km)
      area_index.parquet        monthly local price index by LAD x type (contract 3)
      area_levels.parquet       latest postcode / sector / district price levels
      comparables.parquet       recent sales (no house numbers) for "comparable sales"
      scorecard.parquet         district x type investment scorecard
      rent_by_bedroom.parquet   area rent quartiles by bedrooms
      rent_by_type.parquet      area rent quartiles by property type
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from fairvalue import ATTRIBUTION, DISCLAIMER
from fairvalue.config import Config, load_config
from fairvalue.data import postcodes
from fairvalue.data.features import IMD_FEATURES, PROPERTY_TYPES, static_features
from fairvalue.models.fairvalue_model import FairValueModel
from fairvalue.models.price_index import lookup_log_index, month_id

TYPE_NAMES = {"D": "Detached", "S": "Semi-detached", "T": "Terraced", "F": "Flat/maisonette"}
FEATURE_LABELS = {
    "postcode_level": "Recent prices in this postcode", "sector_level": "Recent prices in this postcode sector",
    "district_level": "Recent prices in this postcode district", "postcode_n": "Number of recent sales in postcode",
    "street_level": "Recent prices on this street", "street_n": "Number of recent sales on this street",
    "sector_n": "Number of recent sales in sector", "district_n": "Number of recent sales in district",
    "prev_value": "Its previous sale price (index-adjusted)", "years_since_prev": "Years since previous sale",
    "has_prev": "Has a previous registered sale", "n_prev_sales": "Number of previous sales",
    "log_index": "Local market level (borough x type index)", "month_index": "Valuation date",
    "calendar_month": "Season", "property_type": "Property type", "is_leasehold": "Tenure (leasehold)",
    "is_new_build": "New build", "dist_km": "Distance from Charing Cross", "bearing": "Direction from centre",
    "x_km": "Location (east-west)", "y_km": "Location (north-south)", "rot30_a": "Location", "rot30_b": "Location",
    "rot60_a": "Location", "rot60_b": "Location", "imd_score": "Deprivation (overall IMD)",
    "imd_income": "Income deprivation", "imd_employment": "Employment deprivation",
    "imd_education": "Education & skills deprivation", "imd_health": "Health deprivation",
    "imd_crime": "Crime", "imd_barriers": "Barriers to housing & services", "imd_living_env": "Living environment",
    "floor_area": "Floor area (EPC)", "energy_rating_num": "Energy rating (EPC)",
    "habitable_rooms": "Habitable rooms (EPC)", "age_band_year": "Construction age (EPC)",
    "epc_matched": "EPC record found",
}


def driver_label(feature: str, row: pd.Series) -> str:
    """Name the driver by this property's actual value, so '+8% Tenure: freehold' reads correctly."""
    v = row.get(feature)
    if feature == "is_leasehold":
        return "Tenure: leasehold" if v == 1 else "Tenure: freehold"
    if feature == "is_new_build":
        return "New build" if v == 1 else "Not a new build"
    if feature == "property_type":
        return f"Property type: {TYPE_NAMES.get(str(v), str(v)).lower()}"
    if feature in ("has_prev", "prev_value", "years_since_prev", "n_prev_sales") and row.get("has_prev") != 1:
        return "No previous sale on record"
    if feature == "has_prev":
        return "Has a previous registered sale"
    if feature == "dist_km" and pd.notna(v):
        return f"Distance from Charing Cross ({float(v):.0f} km)"
    return FEATURE_LABELS.get(feature, feature)


def _clean(v):
    """JSON-safe scalar."""
    if v is None:
        return None
    if isinstance(v, (np.floating, float)):
        return None if not math.isfinite(float(v)) else float(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    return v


class ServiceError(ValueError):
    """User-facing error (e.g. postcode outside the catchment)."""


class FairValueService:
    def __init__(self, artifacts_dir: Path, cfg: Config | None = None):
        self.dir = Path(artifacts_dir)
        self.meta = json.loads((self.dir / "meta.json").read_text())
        self.cfg = cfg or load_config(self.meta.get("config", "base"))
        self.model = FairValueModel.load(self.dir / "model", self.cfg)
        self.cfg = self.model.cfg
        self.geo = pd.read_parquet(self.dir / "geo_postcodes.parquet").set_index("postcode")
        self.sectors = self.geo.groupby("sector").agg(
            easting=("easting", "mean"), northing=("northing", "mean"), lat=("lat", "mean"), lon=("lon", "mean"),
            dist_km=("dist_km", "mean"), district=("district", "first"),
            lad=("lad", lambda s: s.mode().iat[0]), lad_name=("lad_name", lambda s: s.mode().iat[0]),
            **{c: (c, "mean") for c in IMD_FEATURES})
        self.index = pd.read_parquet(self.dir / "area_index.parquet")
        self.index["month"] = pd.PeriodIndex(self.index["month"].astype(str), freq="M")
        lv = pd.read_parquet(self.dir / "area_levels.parquet")
        self.levels = {k: g.set_index("key") for k, g in lv.groupby("level")}
        self.comparables = pd.read_parquet(self.dir / "comparables.parquet")
        self.scorecard_df = pd.read_parquet(self.dir / "scorecard.parquet")
        self.rent_bed = pd.read_parquet(self.dir / "rent_by_bedroom.parquet")
        self.rent_type = pd.read_parquet(self.dir / "rent_by_type.parquet")
        self.serving_month = pd.Period(self.meta["serving_month"], freq="M")

    # ------------------------------------------------------------------
    # Lookups
    # ------------------------------------------------------------------
    def locate(self, postcode: str) -> tuple[dict, str]:
        pc = postcodes.normalise_one(postcode)
        if pc in self.geo.index:
            row = self.geo.loc[pc].to_dict()
            row.update(postcode=pc, sector=self.geo.loc[pc, "sector"])
            return row, "postcode"
        sec = pc[:-2]
        if sec in self.sectors.index:
            row = self.sectors.loc[sec].to_dict()
            row.update(postcode=pc, sector=sec)
            return row, "sector_centroid"
        raise ServiceError(
            f"Postcode {pc} is not inside the {self.cfg['catchment']['radius_km']} km catchment "
            f"around {self.cfg['catchment']['name']} (or is not a valid English postcode).")

    def _level(self, level: str, key: str) -> tuple[float, int]:
        t = self.levels.get(level)
        if t is None or key not in t.index:
            return 0.0, 0
        r = t.loc[key]
        return float(r["value"]), int(r["n"])

    # ------------------------------------------------------------------
    # Contract 4: predict
    # ------------------------------------------------------------------
    def profile_frame(self, profile: dict) -> tuple[pd.DataFrame, dict, str]:
        loc, precision = self.locate(profile["postcode"])
        ptype = profile["property_type"]
        if ptype not in PROPERTY_TYPES:
            raise ServiceError("property_type must be one of D, S, T, F")
        base = pd.DataFrame([{
            "easting": loc["easting"], "northing": loc["northing"], "property_type": ptype,
            "tenure": profile.get("tenure", "F"), "new_build": "Y" if profile.get("new_build") else "N",
            "month": self.serving_month, "lad": loc["lad"], "postcode": loc["postcode"], "sector": loc["sector"],
            "district": loc["district"],
        }])
        feats = static_features(base, self.cfg)
        # The user gives a postcode, not a street: use the postcode's most common street.
        street = loc.get("street_key") if precision == "postcode" else None
        for level, key in [("postcode", loc["postcode"] if precision == "postcode" else None),
                           ("street", street if isinstance(street, str) else None),
                           ("sector", loc["sector"]), ("district", loc["district"])]:
            v, n = self._level(level, key) if key else (0.0, 0)
            feats[f"{level}_level"], feats[f"{level}_n"] = v, n
        log_index = float(lookup_log_index(self.index, base)[0]) if self.cfg["index"]["use"] else 0.0
        feats["log_index"] = log_index
        for c in IMD_FEATURES:
            feats[c] = loc.get(c, np.nan)
        prev_price, prev_date = profile.get("previous_price"), profile.get("previous_date")
        if prev_price and prev_date:
            pm = pd.Period(prev_date[:7], freq="M")
            prev_rows = base.assign(month=pm)
            prev_idx = float(lookup_log_index(self.index, prev_rows)[0]) if self.cfg["index"]["use"] else 0.0
            feats["prev_value"] = math.log(prev_price) - prev_idx
            feats["years_since_prev"] = (month_id(pd.Series([self.serving_month]))[0] - month_id(pd.Series([pm]))[0]) / 12
            feats["has_prev"], feats["n_prev_sales"] = 1, 1
        else:
            feats["prev_value"], feats["years_since_prev"], feats["has_prev"], feats["n_prev_sales"] = np.nan, np.nan, 0, 0
        if "floor_area" in self.model.features:
            fa = profile.get("floor_area")
            feats["floor_area"] = fa if fa else np.nan
            feats["epc_matched"] = 1 if fa else 0
            for c in ["energy_rating_num", "habitable_rooms", "age_band_year"]:
                feats[c] = np.nan
        feats["log_index_row"] = log_index
        feats["lad"] = loc["lad"]
        return feats, loc, precision

    def predict(self, profile: dict) -> dict:
        feats, loc, precision = self.profile_frame(profile)
        p = self.model.predict_frame(feats).iloc[0]
        drivers = [
            {"feature": d["feature"], "label": driver_label(d["feature"], feats.iloc[0]),
             "effect_pct": round(d["effect_pct"], 1)}
            for d in self.model.explain(feats, top=8)[0]
        ]
        warnings = []
        if precision != "postcode":
            warnings.append("Postcode not found; using the centre of its postcode sector.")
        if profile["property_type"] == "F" and profile.get("tenure", "F") == "F":
            warnings.append("Freehold flats are unusual; check the tenure.")
        if profile["property_type"] == "F":
            warnings.append("Lease length is not in the open data; short leases can cut value sharply.")
        if feats["sector_n"].iat[0] < 20:
            warnings.append("Few recent sales nearby, so the estimate rests on wider-area evidence.")
        out = {
            "postcode": str(loc["postcode"]), "sector": str(loc["sector"]), "district": str(loc["district"]),
            "lad": str(loc["lad"]), "lad_name": str(loc.get("lad_name") if pd.notna(loc.get("lad_name")) else loc["lad"]),
            "valuation_month": str(self.serving_month),
            "point": float(p["pred"]), "lo80": float(p["lo80"]), "hi80": float(p["hi80"]),
            "lo90": float(p["lo90"]), "hi90": float(p["hi90"]), "drivers": drivers,
            "comparables": self.comparable_sales(loc["sector"], profile["property_type"]),
            "quote_check": self.quote_check(profile.get("asking_price"), p),
            "warnings": warnings, "location_precision": precision,
        }
        return out

    @staticmethod
    def quote_check(asking: float | None, p: pd.Series) -> dict | None:
        if not asking:
            return None
        vs = (asking / p["pred"] - 1) * 100
        if asking > p["hi90"]:
            pos, msg = "above the 90% band", "The asking price is higher than almost all comparable outcomes."
        elif asking > p["hi80"]:
            pos, msg = "above the 80% band", "The asking price is on the high side of fair value."
        elif asking < p["lo90"]:
            pos, msg = "below the 90% band", "Unusually low: check condition, lease and why it is cheap."
        elif asking < p["lo80"]:
            pos, msg = "below the 80% band", "The asking price is on the low side of fair value."
        else:
            pos, msg = "within the 80% band", "The asking price is consistent with our fair band."
        return {"asking_price": float(asking), "vs_point_pct": round(float(vs), 1), "position": pos, "message": msg}

    def comparable_sales(self, sector: str, ptype: str, n: int = 8) -> list[dict]:
        c = self.comparables[self.comparables["sector"] == sector]
        c = pd.concat([c[c["property_type"] == ptype], c[c["property_type"] != ptype]]).head(n)
        return [{"date": str(r.date)[:10], "price": float(r.price),
                 "street": None if pd.isna(r.street) else str(r.street).title(), "sector": str(r.sector),
                 "property_type": TYPE_NAMES.get(str(r.property_type), str(r.property_type)),
                 "tenure": "Leasehold" if r.tenure == "L" else "Freehold",
                 "new_build": bool(r.new_build == "Y") if pd.notna(r.new_build) else False}
                for r in c.itertuples()]

    # ------------------------------------------------------------------
    # Rents and scorecard
    # ------------------------------------------------------------------
    def rent(self, postcode: str | None = None, lad: str | None = None) -> dict:
        if postcode:
            lad = self.locate(postcode)[0]["lad"]
        bed = self.rent_bed[self.rent_bed["lad"] == lad]
        typ = self.rent_type[self.rent_type["lad"] == lad]
        if bed.empty and typ.empty:
            raise ServiceError(f"No rent statistics for local authority {lad}.")
        name = self.lad_name(lad)
        rows = lambda df, col, labels=None: [  # noqa: E731
            {"category": (labels or {}).get(r[col], r[col]), "lq": _clean(r["lq"]), "median": _clean(r["median"]),
             "uq": _clean(r["uq"])} for _, r in df.iterrows()]
        meta = self.meta.get("rent_meta", {})
        return {"lad": lad, "lad_name": name,
                "by_bedroom": rows(bed, "bedrooms", {"room": "Room", "studio": "Studio", "one_bed": "1 bed",
                                                     "two_bed": "2 beds", "three_bed": "3 beds",
                                                     "four_plus": "4+ beds", "all": "All"}),
                "by_type": rows(typ, "property_type", TYPE_NAMES),
                "period_note": f"ONS quartiles ({meta.get('prms_period', 'Oct 2022 - Sep 2023')}) uplifted to "
                               f"{meta.get('pipr_latest_month', 'latest')} with the ONS Price Index of Private Rents.",
                "note": meta.get("note", "Area-level guide, not a property-specific prediction.")}

    def lad_name(self, lad: str) -> str:
        m = self.geo[self.geo["lad"] == lad]["lad_name"]
        return str(m.iat[0]) if len(m) else lad

    def scorecard(self, district: str, property_type: str) -> dict:
        r = self.scorecard_df[(self.scorecard_df["district"] == district) &
                              (self.scorecard_df["property_type"] == property_type)]
        if r.empty:
            raise ServiceError(f"No scorecard for {district} / {property_type}.")
        return {k: _clean(v) for k, v in r.iloc[0].to_dict().items()}

    def optimize(self, request: dict) -> dict:
        from fairvalue.invest.optimizer import optimize

        return optimize(self.scorecard_df, request)

    def index_series(self, lad: str, property_type: str) -> pd.DataFrame:
        s = self.index[(self.index["lad"] == lad) & (self.index["property_type"] == property_type)]
        return s[["month", "index", "log_index", "n_window"]].dropna().assign(month=lambda d: d["month"].astype(str))

    def info(self) -> dict:
        return {"meta": self.meta, "attribution": ATTRIBUTION, "disclaimer": DISCLAIMER}


@lru_cache(maxsize=4)
def get_service(artifacts_dir: str) -> FairValueService:
    return FairValueService(Path(artifacts_dir))
