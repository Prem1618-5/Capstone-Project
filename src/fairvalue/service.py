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
import re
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
    "postcode_type_level": "Recent prices for this type in postcode", "postcode_type_n": "Recent sales of this type in postcode",
    "sector_type_level": "Recent prices for this type in sector", "sector_type_n": "Recent sales of this type in sector",
    "sector_momentum": "Recent 12-month sector price momentum",
    "has_saon": "Sub-unit / flat address indicator", "paon_is_named": "Named property indicator",
    "index_change_since_prev": "Local market growth since previous sale",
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


PREFERRED_SAMPLE_POSTCODES = ("SW11 6AA", "E17 4AA", "CR0 1AA", "TW12 2AA", "IG11 7AA", "AL1 3AA")
_PREFERRED_SAMPLE_TYPES = {"SW11 6AA": "F", "E17 4AA": "T", "CR0 1AA": "F", "TW12 2AA": "S", "IG11 7AA": "F", "AL1 3AA": "S"}
_DISTRICT_FIELDS = (
    "district", "lad", "lad_name", "property_type",
    "price_mid", "lo80", "hi80", "lo90", "hi90",
    "rent_lq", "rent_median", "rent_uq",
    "yield_low", "yield_mid", "yield_high",
    "appreciation", "volatility", "growth_1y",
    "imd_decile", "neighbourhood_score", "n_sales_12m",
    "lat", "lon", "dist_km", "land_value_note",
)
_DIAGNOSTIC_JSON_REPORTS = (
    ("evaluation", "evaluation.json"),
    ("ablation_summary", "ablation_summary.json"),
    ("stress_test", "stress_test.json"),
    ("provenance", "provenance.json"),
    ("baseline_v1_snapshot", "baseline_v1_snapshot.json"),
)
_COMPACT_RE = re.compile(r"[^A-Z0-9]")


def _clean(v):
    """Recursively convert values into JSON-safe Python primitives."""
    if v is None:
        return None
    if isinstance(v, dict):
        return {str(k): _clean(val) for k, val in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(val) for val in v]
    if isinstance(v, np.ndarray):
        return [_clean(val) for val in v.tolist()]
    if isinstance(v, (np.floating, float)):
        return None if not math.isfinite(float(v)) else float(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, np.str_):
        return str(v)
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v


class ServiceError(ValueError):
    """User-facing error (e.g. postcode outside the catchment)."""


class FairValueService:
    def __init__(self, artifacts_dir: Path, cfg: Config | None = None):
        self.dir = Path(artifacts_dir)
        self.meta = json.loads((self.dir / "meta.json").read_text(encoding="utf-8"))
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
                           ("sector", loc["sector"]), ("district", loc["district"]),
                           ("postcode_type", f"{loc['postcode']}|{ptype}" if precision == "postcode" else None),
                           ("sector_type", f"{loc['sector']}|{ptype}")]:
            v, n = self._level(level, key) if key else (0.0, 0)
            feats[f"{level}_level"], feats[f"{level}_n"] = v, n
        s12, _ = self._level("sector_12m", loc["sector"])
        feats["sector_momentum"] = s12 - feats["sector_level"]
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
            feats["index_change_since_prev"] = log_index - prev_idx
        else:
            feats["prev_value"], feats["years_since_prev"], feats["has_prev"], feats["n_prev_sales"] = np.nan, np.nan, 0, 0
            feats["index_change_since_prev"] = np.nan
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

    # ------------------------------------------------------------------
    # Dual-mode UI helpers: areas, location search, ML diagnostics
    # ------------------------------------------------------------------
    def _suggested_type(self, district: str, default: str = "F") -> str:
        sc = self.scorecard_df
        if len(sc) and "district" in sc.columns and "property_type" in sc.columns:
            sub = sc[sc["district"] == district]
            if len(sub):
                if "n_sales_12m" in sub.columns and sub["n_sales_12m"].notna().any():
                    best = str(sub.sort_values("n_sales_12m", ascending=False).iloc[0]["property_type"])
                else:
                    best = str(sub.iloc[0]["property_type"])
                if best in PROPERTY_TYPES:
                    return best
        return default

    def _sample_postcode_item(self, pc: str, row: pd.Series, suggested_type: str | None = None) -> dict:
        district = str(_clean(row.get("district")) or "")
        lad = str(_clean(row.get("lad")) or "")
        lad_name_val = _clean(row.get("lad_name"))
        lad_name = str(lad_name_val) if lad_name_val else lad
        stype = suggested_type or self._suggested_type(district)
        return {
            "postcode": pc,
            "district": district,
            "lad": lad,
            "lad_name": lad_name,
            "suggested_type": stype,
            "label": f"{pc} · {lad_name}" if lad_name else pc,
        }

    def list_areas(self) -> dict:
        sc = self.scorecard_df
        boroughs: list[dict] = []
        districts: list[dict] = []

        if len(sc):
            if "lad" in sc.columns:
                bdf = sc[["lad", "lad_name"]].dropna(subset=["lad"]).copy()
                if len(bdf):
                    bdf["lad"] = bdf["lad"].astype(str)
                    bdf["lad_name"] = bdf["lad_name"].where(bdf["lad_name"].notna(), bdf["lad"]).astype(str)
                    lad_map = bdf.groupby("lad")["lad_name"].agg(
                        lambda s: s.mode().iat[0] if len(s.mode()) else s.iloc[0]
                    )
                    boroughs = sorted(
                        ({"lad": str(lad), "lad_name": str(name)} for lad, name in lad_map.items()),
                        key=lambda x: (x["lad_name"].lower(), x["lad"]),
                    )

            for rec in sc.to_dict(orient="records"):
                item = {col: _clean(rec.get(col)) for col in _DISTRICT_FIELDS}
                pt = str(item.get("property_type") or "")
                item["property_type"] = pt
                item["property_type_name"] = TYPE_NAMES.get(pt, pt)
                item["district"] = str(item.get("district") or "")
                item["lad"] = str(item.get("lad") or "")
                item["lad_name"] = str(item.get("lad_name") or item["lad"])
                districts.append(item)

        samples: list[dict] = []
        seen_pcs: set[str] = set()
        seen_lads: set[str] = set()
        for cand in PREFERRED_SAMPLE_POSTCODES:
            pc = postcodes.normalise_one(cand)
            if pc in self.geo.index and pc not in seen_pcs:
                row = self.geo.loc[pc]
                if isinstance(row, pd.DataFrame):
                    row = row.iloc[0]
                item = self._sample_postcode_item(pc, row, suggested_type=_PREFERRED_SAMPLE_TYPES.get(pc))
                samples.append(item)
                seen_pcs.add(pc)
                if item["lad"]:
                    seen_lads.add(item["lad"])

        if len(samples) < 4 and len(self.geo):
            geo_pool = self.geo
            if "terminated" in geo_pool.columns:
                live_mask = ~geo_pool["terminated"].astype("boolean").fillna(False).to_numpy(bool)
                if live_mask.any():
                    geo_pool = geo_pool[live_mask]
            if "lad" in geo_pool.columns and geo_pool["lad"].notna().any():
                geo_pool = geo_pool[geo_pool["lad"].notna()]
            sort_cols = [c for c in ("lad_name", "lad", "dist_km") if c in geo_pool.columns]
            ordered = geo_pool.sort_values(sort_cols, kind="mergesort") if sort_cols else geo_pool
            by_lad = ordered.drop_duplicates(subset=["lad"]) if "lad" in ordered.columns else ordered
            for pc_raw, row in by_lad.iterrows():
                pc = str(pc_raw)
                if pc in seen_pcs:
                    continue
                lad = str(_clean(row.get("lad")) or "")
                if lad and lad in seen_lads:
                    continue
                samples.append(self._sample_postcode_item(pc, row))
                seen_pcs.add(pc)
                if lad:
                    seen_lads.add(lad)
                if len(samples) >= 6:
                    break

            if len(samples) < 6:
                by_dist = ordered.drop_duplicates(subset=["district"]) if "district" in ordered.columns else ordered
                for pool in (by_dist, ordered):
                    for pc_raw, row in pool.iterrows():
                        pc = str(pc_raw)
                        if pc in seen_pcs:
                            continue
                        samples.append(self._sample_postcode_item(pc, row))
                        seen_pcs.add(pc)
                        if len(samples) >= 6:
                            break
                    if len(samples) >= 6:
                        break

        return {"boroughs": boroughs, "districts": districts, "sample_postcodes": samples}

    def _ensure_search_cache(self) -> dict:
        cache = getattr(self, "_search_cache", None)
        if cache is not None:
            return cache

        sc = self.scorecard_df
        area_source = sc if len(sc) else self.geo.reset_index()

        borough_entries: list[tuple[str, str, str]] = []
        if len(area_source) and "lad" in area_source.columns:
            bdf = area_source[["lad", "lad_name"]].dropna(subset=["lad"]).copy()
            if len(bdf):
                bdf["lad"] = bdf["lad"].astype(str)
                bdf["lad_name"] = bdf["lad_name"].where(bdf["lad_name"].notna(), bdf["lad"]).astype(str)
                lad_map = bdf.groupby("lad")["lad_name"].agg(
                    lambda s: s.mode().iat[0] if len(s.mode()) else s.iloc[0]
                )
                borough_entries = sorted(
                    ((str(lad), str(name), str(name).lower()) for lad, name in lad_map.items()),
                    key=lambda x: (x[2], x[0]),
                )

        district_entries: list[tuple[str, str, str | None, str | None]] = []
        if len(area_source) and "district" in area_source.columns:
            ddf = area_source.dropna(subset=["district"]).drop_duplicates(subset=["district"])
            for rec in ddf[["district", "lad", "lad_name"]].to_dict(orient="records"):
                dist = str(_clean(rec.get("district")) or "")
                if not dist:
                    continue
                lad_val = _clean(rec.get("lad"))
                lad_str = str(lad_val) if lad_val else None
                ln_val = _clean(rec.get("lad_name"))
                ln_str = str(ln_val) if ln_val else lad_str
                district_entries.append((dist, dist.upper(), lad_str, ln_str))
            district_entries.sort(key=lambda x: x[1])

        pcs = [str(p) for p in self.geo.index]
        pcs_upper = [p.upper() for p in pcs]
        compacts = [_COMPACT_RE.sub("", p) for p in pcs_upper]
        if "terminated" in self.geo.columns:
            is_live = (~self.geo["terminated"].astype("boolean").fillna(False).to_numpy(bool)).tolist()
            order = sorted(range(len(pcs)), key=lambda i: (0 if is_live[i] else 1, pcs_upper[i]))
        else:
            is_live = None
            order = sorted(range(len(pcs)), key=lambda i: pcs_upper[i])

        cache = {
            "boroughs": borough_entries,
            "districts": district_entries,
            "pcs": pcs,
            "pcs_upper": pcs_upper,
            "compacts": compacts,
            "is_live": is_live,
            "order": order,
        }
        self._search_cache = cache
        return cache

    def search_locations(self, query: str, limit: int = 8) -> list[dict]:
        q_clean = " ".join((query or "").strip().split())
        if not q_clean or limit <= 0:
            return []
        limit = int(limit)
        q_upper = q_clean.upper()
        q_lower = q_clean.lower()
        q_compact = _COMPACT_RE.sub("", q_upper)
        if not q_compact and not any(ch.isalnum() for ch in q_clean):
            return []

        cache = self._ensure_search_cache()
        exact_districts: list[dict] = []
        dist_prefix: list[dict] = []
        dist_sub: list[dict] = []
        for dist, dist_up, lad, lad_name in cache["districts"]:
            item = {
                "kind": "district",
                "value": dist,
                "label": f"{dist} · {lad_name}" if lad_name else dist,
                "district": dist,
                "lad": lad,
                "lad_name": lad_name,
            }
            if dist_up == q_upper:
                exact_districts.append(item)
            elif q_compact and dist_up.startswith(q_compact):
                dist_prefix.append(item)
            elif q_compact and q_compact in dist_up:
                dist_sub.append(item)
        district_matches = dist_prefix + dist_sub

        borough_prefix: list[dict] = []
        borough_sub: list[dict] = []
        for lad, lad_name, ln_low in cache["boroughs"]:
            item = {
                "kind": "borough",
                "value": lad,
                "label": lad_name,
                "district": None,
                "lad": lad,
                "lad_name": lad_name,
            }
            if ln_low.startswith(q_lower):
                borough_prefix.append(item)
            elif q_lower in ln_low:
                borough_sub.append(item)
        borough_matches = borough_prefix + borough_sub

        pc_indices: list[int] = []
        if len(q_compact) >= 2 or " " in q_clean:
            pcs_upper = cache["pcs_upper"]
            compacts = cache["compacts"]
            is_live = cache["is_live"]
            order = cache["order"]
            live_exact: list[int] = []
            live_other: list[int] = []
            term_exact: list[int] = []
            term_other: list[int] = []
            has_space = " " in q_clean
            space_prefix = q_upper + " "

            for i in order:
                live_flag = True if is_live is None else is_live[i]
                if has_space:
                    if pcs_upper[i].startswith(q_upper):
                        (live_exact if live_flag else term_exact).append(i)
                else:
                    if pcs_upper[i].startswith(space_prefix):
                        (live_exact if live_flag else term_exact).append(i)
                    elif q_compact and compacts[i].startswith(q_compact):
                        (live_other if live_flag else term_other).append(i)
                if len(live_exact) >= limit:
                    break

            pc_indices = (live_exact + live_other + term_exact + term_other)[:limit]
            if has_space and not pc_indices and len(q_compact) >= 5:
                for i in order:
                    if compacts[i].startswith(q_compact):
                        pc_indices.append(i)
                        if len(pc_indices) >= limit:
                            break

        pc_items: list[dict] = []
        pcs = cache["pcs"]
        for i in pc_indices:
            row = self.geo.iloc[i]
            pc = pcs[i]
            dist_val = _clean(row.get("district"))
            lad_val = _clean(row.get("lad"))
            ln_val = _clean(row.get("lad_name"))
            dist_str = str(dist_val) if dist_val else None
            lad_str = str(lad_val) if lad_val else None
            ln_str = str(ln_val) if ln_val else lad_str
            pc_items.append({
                "kind": "postcode",
                "value": pc,
                "label": f"{pc} · {ln_str}" if ln_str else pc,
                "district": dist_str,
                "lad": lad_str,
                "lad_name": ln_str,
            })

        results: list[dict] = []
        results.extend(exact_districts)
        results.extend(borough_matches)
        if len(results) < limit:
            rem = limit - len(results)
            half = max(1, rem // 2)
            dist_cap = half if pc_items and len(district_matches) > half else rem
            results.extend(district_matches[:dist_cap])
            results.extend(pc_items[: max(0, limit - len(results))])
            if len(results) < limit and dist_cap < len(district_matches):
                results.extend(district_matches[dist_cap : dist_cap + (limit - len(results))])
        return results[:limit]

    @staticmethod
    def _read_optional_json(path: Path) -> dict | None:
        if not path.is_file():
            return None
        try:
            return _clean(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            return None

    @staticmethod
    def _read_optional_text(path: Path) -> str | None:
        if not path.is_file():
            return None
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return None

    def _resolve_reports_dir(self, reports_dir: Path | None = None) -> Path:
        if reports_dir is not None:
            return Path(reports_dir)
        sibling = self.dir.parent / "reports"
        if sibling.exists():
            return sibling
        try:
            return Path(self.cfg.path("reports"))
        except (AttributeError, KeyError, TypeError):
            return sibling

    def ml_diagnostics(self, reports_dir: Path | None = None) -> dict:
        rep = self._resolve_reports_dir(reports_dir)

        feature_importance: list[dict] = []
        est = getattr(self.model, "estimator", None)
        if est is not None and hasattr(est, "feature_importance"):
            imp = est.feature_importance()
            if imp is not None:
                items = imp.items() if hasattr(imp, "items") else []
                for feat, val in items:
                    f_str = str(feat)
                    v_clean = _clean(val)
                    gain = float(v_clean) if v_clean is not None else 0.0
                    feature_importance.append({
                        "feature": f_str,
                        "label": FEATURE_LABELS.get(f_str, f_str),
                        "gain_share": gain,
                    })

        cal = getattr(self.model, "calibrator", None)
        conformal = _clean(cal.to_dict()) if cal is not None and hasattr(cal, "to_dict") else {}

        out: dict = {
            "meta": _clean(self.meta),
            "conformal": conformal,
            "feature_importance": feature_importance,
        }
        for key, filename in _DIAGNOSTIC_JSON_REPORTS:
            out[key] = self._read_optional_json(rep / filename)
        out["before_after_md"] = self._read_optional_text(rep / "before_after_comparison.md")
        return out


@lru_cache(maxsize=4)
def get_service(artifacts_dir: str) -> FairValueService:
    return FairValueService(Path(artifacts_dir))
