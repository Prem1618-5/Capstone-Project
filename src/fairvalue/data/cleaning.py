"""Raw sales -> clean_sales (contract 1), logging every row that is dropped and why.

Two stages, so the expensive raw read is cached and the cleaning rules can change freely:

``load_ring_sales``  read the Price Paid Data files and keep sales whose postcode is an English postcode
                     inside the load ring (70 km). Cached on disk, keyed by the load settings only.
``clean_sales``      version/delete handling, data window, property type, duplicates, then the
                     *configured* history rules (category, price limits, training ring, robust outliers).

Two flags instead of one filter (see docs/data_card.md):

``in_history``  passes the configured rules. Trains the model and feeds the index and area features.
``in_eval``     passes a FIXED filter (category A, D/S/T/F, GBP 10k-20m, inside the catchment). Calibration
                and test rows come only from here, so ablations never change what is scored.

The provenance log balances: raw rows = rows kept in history + rows dropped, by reason.
"""

from __future__ import annotations

import copy
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from fairvalue.config import Config
from fairvalue.data import sources
from fairvalue.data.geo import build_geo
from fairvalue.models.price_index import build_area_index, lookup_log_index
from fairvalue.provenance import DropRecord, ProvenanceLog, SourceRecord

log = logging.getLogger(__name__)

CLEAN_SALES_COLUMNS = [
    "transaction_id", "price", "date", "month", "postcode", "sector", "district", "lad", "lad_name",
    "property_type", "new_build", "tenure", "ppd_category", "address_key", "paon", "saon", "street", "town",
    "easting", "northing", "dist_km", "in_history", "in_eval",
]

# The evaluation filter is deliberately NOT read from the config: ablations must not be able to move it.
EVAL_CATEGORIES = ("A",)
EVAL_TYPES = ("D", "S", "T", "F")
EVAL_MIN_PRICE, EVAL_MAX_PRICE = 10_000, 20_000_000
MAD_SCALE = 1.4826  # makes the median absolute deviation comparable to a standard deviation


def make_address_key(saon: pd.Series, paon: pd.Series, street: pd.Series, postcode: pd.Series) -> pd.Series:
    """Normalised ``SAON|PAON|STREET|POSTCODE`` key: the identity of a property across its sales."""
    parts = [s.astype("string").fillna("").str.upper().str.replace(r"\s+", " ", regex=True).str.strip()
             for s in (saon, paon, street, postcode)]
    return (parts[0] + "|" + parts[1] + "|" + parts[2] + "|" + parts[3]).astype(str)


# ---------------------------------------------------------------------------
# Provenance persistence
# ---------------------------------------------------------------------------
def _load_prov(path: Path) -> ProvenanceLog:
    """Rebuild a ProvenanceLog from the JSON written by ``ProvenanceLog.save``."""
    p = json.loads(Path(path).read_text(encoding="utf-8"))
    return ProvenanceLog(rows_in=p["rows_in"], sources=[SourceRecord(**s) for s in p["sources"]],
                         drops=[DropRecord(**d) for d in p["drops"]], notes=list(p["notes"]), rows_out=p["rows_out"])


# ---------------------------------------------------------------------------
# Stage 1: read the raw Price Paid files
# ---------------------------------------------------------------------------
def _raw_signature(cfg: Config) -> list[tuple[str, int]]:
    """Names and sizes of every raw input the load reads, so a re-download or a regenerated synthetic
    dataset never reuses a cache built from different files."""
    files = [*sources.ppd_files(cfg), cfg.raw_file("lookup_csv"), cfg.raw_file("imd_csv"),
             *sorted(cfg.raw_file("codepoint_dir").glob("*.csv"))]
    return [(f.name, f.stat().st_size) for f in files if f.exists()]


def _ring_cache_dir(cfg: Config) -> Path:
    """Cache folder for the raw load. The key covers the load settings and the raw files, not the cleaning
    rules, so changing a cleaning rule never triggers a re-read of the 6 GB of source files."""
    c = cfg["catchment"]
    key = Config({"sources": cfg["sources"], "centre": [c["easting"], c["northing"], c["load_ring_km"]],
                  "raw": _raw_signature(cfg)}).fingerprint()
    return cfg.path("interim") / f"ring_{key}"


def _parse_dates(text: pd.Series) -> pd.Series:
    out = pd.to_datetime(text, format="%Y-%m-%d %H:%M", errors="coerce")
    bad = out.isna() & text.notna()
    if bad.any():  # tolerate other layouts (e.g. date only) rather than silently losing the rows
        out[bad] = pd.to_datetime(text[bad], errors="coerce")
    return out.astype("datetime64[ns]")


def load_ring_sales(cfg: Config, use_cache: bool = True) -> tuple[pd.DataFrame, pd.DataFrame, ProvenanceLog]:
    """Return ``(sales, geo, provenance)``: raw sales inside the load ring, the postcode geography, and the
    provenance of the load stage (raw rows read, and rows dropped for a missing or out-of-ring postcode)."""
    cache = _ring_cache_dir(cfg)
    if use_cache and (cache / "complete").exists():
        log.info("Loaded raw sales from cache %s", cache.name)
        return (pd.read_parquet(cache / "sales.parquet"), pd.read_parquet(cache / "geo.parquet"),
                _load_prov(cache / "provenance.json"))

    t = time.time()
    files = sources.ppd_files(cfg)
    if not files:
        raise FileNotFoundError(f"No Price Paid files matching {cfg['sources']['files']['ppd_glob']!r} in "
                                f"{cfg.path('raw')}. Run `fairvalue download` (or `fairvalue synthetic`).")
    geo, geo_notes = build_geo(cfg)
    log.info("Geography: %d postcodes inside %s km (%.0fs)", len(geo), cfg["catchment"]["load_ring_km"], time.time() - t)
    inside = set(geo["postcode"])

    prov = ProvenanceLog()
    inside_bc = inside

    def _read_one(path: Path) -> tuple[pd.DataFrame, int, int, int]:
        kept, rows_in, miss, out = [], 0, 0, 0
        for chunk in sources.iter_ppd_chunks(path):
            rows_in += len(chunk)
            no_pc = chunk["postcode"].isna()
            keep = chunk["postcode"].isin(inside_bc).to_numpy() & ~no_pc.to_numpy()
            miss += int(no_pc.sum())
            out += int((~no_pc.to_numpy() & ~keep).sum())
            if keep.any():
                kept.append(chunk.loc[keep])
        part = pd.concat(kept, ignore_index=True) if kept else pd.DataFrame(columns=sources.PPD_KEPT)
        part["price"] = pd.to_numeric(part["price"], errors="coerce")
        part["date"] = _parse_dates(part["date"])
        return part, rows_in, miss, out

    parts, missing, outside = [], 0, 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        for path, (part, n_in, m_cnt, o_cnt) in zip(files, pool.map(_read_one, files), strict=True):
            prov.rows_in += n_in
            missing += m_cnt
            outside += o_cnt
            parts.append(part)
            log.info("%s: %d sales kept (%.0fs)", path.name, len(part), time.time() - t)
    sales = pd.concat(parts, ignore_index=True)
    del parts

    prov.drops += [DropRecord("load", "missing_postcode", missing),
                   DropRecord("load", "outside_load_ring_or_non_england_postcode", outside)]
    for path in files:
        prov.add_source(f"HMLR PPD {path.stem}", path, url=cfg["sources"]["ppd_url"].format(year=path.stem[3:]))
    prov.add_source("ONS postcode lookup", cfg.raw_file("lookup_csv"), url=cfg["sources"]["lookup_url"])
    prov.add_source("IMD 2025 File 7", cfg.raw_file("imd_csv"), url=cfg["sources"]["imd_url"])
    prov.notes += geo_notes
    prov.note(f"Code-Point Open: {len(list(cfg.raw_file('codepoint_dir').glob('*.csv')))} area files")

    if use_cache:
        cache.mkdir(parents=True, exist_ok=True)
        sales.to_parquet(cache / "sales.parquet", index=False)
        geo.to_parquet(cache / "geo.parquet", index=False)
        prov.save(cache / "provenance.json")
        (cache / "complete").write_text("ok", encoding="utf-8")  # written last = cache complete
    log.info("Raw load: %d rows read, %d kept (%.0fs)", prov.rows_in, len(sales), time.time() - t)
    return sales, geo, prov


# ---------------------------------------------------------------------------
# Robust outliers
# ---------------------------------------------------------------------------
def mad_outliers(cfg: Config, df: pd.DataFrame) -> pd.Series:
    """Flag sales whose log price is more than ``cleaning.mad_z`` robust SDs from the local index.

    The residual is ``log(price) - log_index`` (the index is built from `df` and is past-only). Its centre
    and scale (median and MAD) are estimated on rows dated **before** ``split.calib_start`` only, so no
    price from the calibration or test period can influence which rows are flagged.
    """
    z = float(cfg["cleaning"]["mad_z"])
    resid = np.log(df["price"].to_numpy(float)) - lookup_log_index(build_area_index(cfg, df), df)
    pre = (df["date"] < pd.Timestamp(cfg["split"]["calib_start"])).to_numpy() & np.isfinite(resid)
    if pre.sum() < 30:  # too little history to know what "normal" looks like: flag nothing
        return pd.Series(False, index=df.index)
    centre = np.median(resid[pre])
    scale = MAD_SCALE * np.median(np.abs(resid[pre] - centre))
    if not scale > 0:
        return pd.Series(False, index=df.index)
    with np.errstate(invalid="ignore"):
        flagged = np.abs(resid - centre) > z * scale  # NaN residual (no index yet) compares False
    return pd.Series(flagged, index=df.index)


# ---------------------------------------------------------------------------
# Stage 2: clean
# ---------------------------------------------------------------------------
class _Waterfall:
    """Sequential drop rules over one frame: each row is counted under the first rule that removes it."""

    def __init__(self, n: int, prov: ProvenanceLog):
        self.alive = np.ones(n, bool)
        self.prov = prov

    def drop(self, mask, stage: str, reason: str) -> int:
        mask = np.asarray(mask, bool) & self.alive
        n = int(mask.sum())
        self.prov.drops.append(DropRecord(stage, reason, n))
        self.alive &= ~mask
        return n


def clean_sales(cfg: Config, sales: pd.DataFrame, geo: pd.DataFrame,
                load_prov: ProvenanceLog) -> tuple[pd.DataFrame, ProvenanceLog]:
    """Apply the cleaning rules. `sales` and `load_prov` are not modified; the returned provenance log is
    a copy that continues the load stage's log and balances against the rows kept in history."""
    prov = copy.deepcopy(load_prov)
    cc, window = cfg["cleaning"], cfg["data_window"]
    start, end = pd.Timestamp(window["start"]), pd.Timestamp(window["end"]) + pd.Timedelta(days=1)

    # -- record versions, data window, property type, duplicates -------------------------
    w = _Waterfall(len(sales), prov)
    w.drop(sales["transaction_id"].duplicated(keep="last").to_numpy(), "clean", "superseded_record_version")
    w.drop((sales["record_status"] == "D").to_numpy(), "clean", "deleted_record")
    date = sales["date"]
    w.drop((date.isna() | (date < start) | (date >= end)).to_numpy(), "clean", "outside_data_window_or_bad_date")
    w.drop((~sales["property_type"].isin(EVAL_TYPES)).to_numpy(), "clean", "property_type_other")
    pos = np.flatnonzero(w.alive)
    sub = sales.iloc[pos]
    key = make_address_key(sub["saon"], sub["paon"], sub["street"], sub["postcode"])
    dup = pd.DataFrame({"k": key.to_numpy(), "d": sub["date"].to_numpy(), "p": sub["price"].to_numpy()}).duplicated()
    dup_mask = np.zeros(len(sales), bool)
    dup_mask[pos[dup.to_numpy()]] = True
    w.drop(dup_mask, "clean", "duplicate_sale")

    c = sales.loc[w.alive].reset_index(drop=True)
    c["address_key"] = make_address_key(c["saon"], c["paon"], c["street"], c["postcode"]).to_numpy()
    c["month"] = c["date"].dt.to_period("M")
    g = geo.set_index("postcode")
    for col in ["sector", "district", "lad", "lad_name", "easting", "northing", "dist_km"]:
        c[col] = c["postcode"].map(g[col])

    # -- configured history rules ---------------------------------------------------------
    h = _Waterfall(len(c), prov)
    price, dist = c["price"].to_numpy(float), c["dist_km"].to_numpy(float)
    h.drop(c["dist_km"].isna().to_numpy(), "history", "postcode_without_geography")
    h.drop((~c["ppd_category"].isin(cc["categories"])).to_numpy(), "history", "ppd_category_not_selected")
    rule = cc["outlier_rule"]
    if rule in ("hard", "mad"):
        h.drop(~((price >= cc["min_price"]) & (price <= cc["max_price"])), "history", "price_outside_hard_limits")
    h.drop(~(price > 0), "history", "non_positive_price")
    h.drop(dist > cfg["catchment"]["train_ring_km"], "history", "outside_training_ring")
    h.drop((~c["property_type"].isin(cc["property_types"])).to_numpy(), "history", "property_type_not_selected")
    if rule == "mad":
        flagged = np.zeros(len(c), bool)
        flagged[np.flatnonzero(h.alive)] = mad_outliers(cfg, c.loc[h.alive]).to_numpy()
        h.drop(flagged, "history", f"robust_outlier_mad_z>{cc['mad_z']}")
    in_history = h.alive

    in_eval = (c["ppd_category"].isin(EVAL_CATEGORIES) & c["property_type"].isin(EVAL_TYPES)
               & (c["price"] >= EVAL_MIN_PRICE) & (c["price"] <= EVAL_MAX_PRICE)
               & (c["dist_km"] <= cfg["catchment"]["radius_km"])).to_numpy()
    prov.note(f"Rows kept only for evaluation (fixed test filter, dropped from history): "
              f"{int((in_eval & ~in_history).sum()):,}")
    prov.assert_balanced(int(in_history.sum()))

    keep = in_history | in_eval
    out = c.loc[keep].copy()
    out["price"] = out["price"].astype("int64")
    for col in ("easting", "northing", "dist_km"):
        out[col] = out[col].astype("float32")
    out["in_history"], out["in_eval"] = in_history[keep], in_eval[keep]
    return out[CLEAN_SALES_COLUMNS].reset_index(drop=True), prov
