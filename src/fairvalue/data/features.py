"""clean_sales -> model_features (contract 2).

Everything time-dependent here is *past-only*: a feature for a sale in month ``m`` is computed
from sales registered in months ``<= m - 1 - lag`` (``features.as_of_lag_months``). That is the
registration delay: a sale only reaches the Land Registry weeks after completion.

    area levels   mean premium over the local index of recent sales in the same postcode / street /
                  sector / district, shrunk towards 0 with ``n / (n + K)``
    repeat sales  the property's own previous registered sale (index-adjusted), its age and count
    splits        by date only: train < inner_valid < calib < test (never random)
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from fairvalue.config import Config
from fairvalue.models.price_index import build_area_index, lookup_log_index, month_id

PROPERTY_TYPES = ["D", "S", "T", "F"]  # detached, semi-detached, terraced, flat/maisonette
IMD_FEATURES = ["imd_score", "imd_income", "imd_employment", "imd_education", "imd_health", "imd_crime",
                "imd_barriers", "imd_living_env"]
EPC_FEATURES = ["floor_area", "energy_rating_num", "habitable_rooms", "age_band_year", "epc_matched"]
PREV_FEATURES = ["prev_value", "years_since_prev", "has_prev", "n_prev_sales", "index_change_since_prev"]
STATIC_FEATURES = ["property_type", "is_leasehold", "is_new_build", "has_saon", "paon_is_named",
                   "x_km", "y_km", "dist_km", "bearing", "rot30_a", "rot30_b", "rot60_a", "rot60_b",
                   "month_index", "calendar_month"]

# (column holding the group key, config key of its window in months, shrinkage strength K)
LEVELS = [("postcode", "postcode_window", 3.0), ("street", "postcode_window", 3.0),
          ("sector", "sector_window", 5.0), ("district", "district_window", 10.0),
          ("postcode_type", "postcode_window", 3.0), ("sector_type", "sector_window", 5.0)]

MONTH_ORIGIN = pd.Period("2010-01", freq="M")  # month_index = months since this month
SPLITS = ["train", "inner_valid", "calib", "test", "none"]


def use_epc(cfg: Config) -> bool:
    """False when the config turns EPC features off (``epc.use: off``); "auto" means use them if present."""
    v = cfg["epc"]["use"]
    return not (v is False or str(v).strip().lower() in {"off", "false", "no", "none", "0"})


def feature_columns(cfg: Config, epc_available: bool) -> list[str]:
    cols = list(STATIC_FEATURES)
    for level, _, _ in LEVELS:
        cols += [f"{level}_level", f"{level}_n"]
    cols.append("sector_momentum")
    if cfg["index"]["use"]:
        cols.append("log_index")
    if cfg["features"]["neighbourhood"]:
        cols += IMD_FEATURES
    if cfg["features"]["repeat_sale"]:
        cols += PREV_FEATURES
    if epc_available and use_epc(cfg):
        cols += EPC_FEATURES
    return cols


# ---------------------------------------------------------------------------
# Static (time-invariant per property) features
# ---------------------------------------------------------------------------
def static_features(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Property, location and date features from ``easting, northing, property_type, tenure,
    new_build, month``. Shared by training and by the service (one property at a time)."""
    c = cfg["catchment"]
    x = (df["easting"].to_numpy(float) - c["easting"]) / 1000.0
    y = (df["northing"].to_numpy(float) - c["northing"]) / 1000.0
    out = pd.DataFrame(index=df.index)
    out["property_type"] = pd.Categorical(df["property_type"].astype(str), categories=PROPERTY_TYPES)
    out["is_leasehold"] = (df["tenure"].astype(str) == "L").astype("int8")
    out["is_new_build"] = (df["new_build"].astype(str) == "Y").astype("int8")
    if "saon" in df.columns:
        out["has_saon"] = (df["saon"].notna() & (df["saon"].astype("string").str.strip() != "")).astype("int8")
    else:
        out["has_saon"] = (df["property_type"].astype(str) == "F").astype("int8")
    if "paon" in df.columns:
        pstr = df["paon"].astype("string").fillna("").str.strip()
        out["paon_is_named"] = (pstr.str.contains(r"[A-Za-z]", regex=True) & ~pstr.str.match(r"^\d+[A-Za-z]?$")).astype("int8")
    else:
        out["paon_is_named"] = np.zeros(len(df), dtype="int8")
    out["x_km"], out["y_km"] = x.astype("float32"), y.astype("float32")
    out["dist_km"] = np.hypot(x, y).astype("float32")
    out["bearing"] = (np.degrees(np.arctan2(x, y)) % 360.0).astype("float32")  # compass bearing from centre, north = 0
    for deg in (30, 60):  # rotated axes help trees split diagonal areas (a ridge, a river)
        t = np.radians(deg)
        out[f"rot{deg}_a"] = (x * np.cos(t) - y * np.sin(t)).astype("float32")
        out[f"rot{deg}_b"] = (x * np.sin(t) + y * np.cos(t)).astype("float32")
    months = pd.PeriodIndex(df["month"], freq="M")
    out["month_index"] = (month_id(months) - int(month_id(pd.Series([MONTH_ORIGIN]))[0])).astype("int32")
    out["calendar_month"] = months.month.to_numpy().astype("int32")
    return out


# ---------------------------------------------------------------------------
# Past-only grouped sums
# ---------------------------------------------------------------------------
def trailing_group_sum(keys: np.ndarray, months: np.ndarray, values: np.ndarray, query_keys: np.ndarray,
                       query_months: np.ndarray, window: int, lag: int) -> tuple[np.ndarray, np.ndarray]:
    """For each query (key q, month t): the sum and count of ``values`` of history rows with the same key
    whose month lies in ``[t - lag - window, t - lag - 1]``.

    One global cumulative sum over history sorted by (key, month); every query is then answered with two
    binary searches (``sum = csum[hi] - csum[lo]``), O(N log N) instead of a loop per row. A query month never
    sees its own month or later months, so nothing leaks from the future. Rows whose value is not finite do
    not count.
    """
    keys, query_keys = np.asarray(keys), np.asarray(query_keys)
    months, query_months = np.asarray(months, np.int64), np.asarray(query_months, np.int64)
    values = np.asarray(values, float)
    uniq = pd.Index(keys).unique()
    kc = uniq.get_indexer(keys).astype(np.int64)
    qc = uniq.get_indexer(query_keys).astype(np.int64)  # -1 = key never seen in history

    m0 = int(min(months.min(initial=0), query_months.min(initial=0))) - window - lag - 2
    mh, qm = months - m0, query_months - m0
    big = int(max(mh.max(initial=0), qm.max(initial=0))) + 2

    valid = np.isfinite(values)
    order = np.lexsort((mh, kc))
    comp = kc[order] * big + mh[order]
    csum = np.concatenate([[0.0], np.cumsum(np.where(valid, values, 0.0)[order])])
    ccnt = np.concatenate([[0], np.cumsum(valid[order].astype(np.int64))])

    lo_m = np.clip(qm - lag - window, 0, big - 1)
    hi_m = np.clip(qm - lag - 1, 0, big - 1)
    lo = np.searchsorted(comp, qc * big + lo_m, side="left")
    hi = np.searchsorted(comp, qc * big + hi_m, side="right")
    seen = qc >= 0
    total = np.where(seen, csum[hi] - csum[lo], 0.0)
    count = np.where(seen, ccnt[hi] - ccnt[lo], 0)
    return total, count


def _level_features(mf: pd.DataFrame, value: np.ndarray, hist_mask: np.ndarray, cfg: Config) -> dict[str, np.ndarray]:
    """Past-only shrunk premium levels, sale counts, and 12m sector momentum for every row."""
    lag = int(cfg["features"]["as_of_lag_months"])
    mids = month_id(mf["month"])
    out = {}
    for level, window_key, k in LEVELS:
        key = mf[level].astype(object).where(mf[level].notna(), None).to_numpy()  # None = no key, level stays 0
        use = hist_mask & pd.notna(key)
        s, n = trailing_group_sum(key[use], mids[use], value[use], key, mids, int(cfg["features"][window_key]), lag)
        out[f"{level}_level"] = (s / (n + k)).astype("float32")
        out[f"{level}_n"] = n.astype("int32")
    sec_key = mf["sector"].astype(object).where(mf["sector"].notna(), None).to_numpy()
    sec_use = hist_mask & pd.notna(sec_key)
    s12, n12 = trailing_group_sum(sec_key[sec_use], mids[sec_use], value[sec_use], sec_key, mids, 12, lag)
    sec12 = (s12 / (n12 + 5.0)).astype("float32")
    out["sector_momentum"] = (sec12 - out["sector_level"]).astype("float32")
    return out


def _previous_sale_features(mf: pd.DataFrame, value: np.ndarray, hist_mask: np.ndarray, cfg: Config) -> dict:
    """The property's own previous registered sale as of each row's month (rung C).

    Candidates are history rows of the same address registered by month ``m - lag - 1`` (so never the row
    itself); the latest one wins.
    """
    lag = int(cfg["features"]["as_of_lag_months"])
    mids = month_id(mf["month"])
    dates = mf["date"].to_numpy("datetime64[ns]")
    key = mf["address_key"].to_numpy()
    log_idx = mf["log_index_row"].to_numpy(float)
    cand = hist_mask & np.isfinite(value)
    n = len(mf)
    if not cand.any():
        return {"prev_value": np.full(n, np.nan, dtype="float32"), "years_since_prev": np.full(n, np.nan, dtype="float32"),
                "has_prev": np.zeros(n, "int8"), "n_prev_sales": np.zeros(n, "int32"),
                "index_change_since_prev": np.full(n, np.nan, dtype="float32")}

    uniq = pd.Index(key[cand]).unique()
    hc = uniq.get_indexer(key[cand]).astype(np.int64)
    qc = uniq.get_indexer(key).astype(np.int64)
    mmin = int(mids.min())
    big = int(mids.max()) - mmin + 4
    h_m = mids[cand] - mmin + 1  # 1..big-3, so month 0 is "before everything"
    order = np.lexsort((dates[cand], h_m, hc))
    comp = hc[order] * big + h_m[order]
    s_val, s_date, s_idx = value[cand][order], dates[cand][order], log_idx[cand][order]

    bound = np.clip(mids - lag - 1 - mmin + 1, 0, big - 1)
    start = np.searchsorted(comp, qc * big, side="left")
    end = np.searchsorted(comp, qc * big + bound, side="right")  # exclusive
    seen = (qc >= 0) & (end > start)
    last = np.clip(end - 1, 0, len(comp) - 1)
    days = (dates - s_date[last]) / np.timedelta64(1, "D")
    return {
        "prev_value": np.where(seen, s_val[last], np.nan).astype("float32"),
        "years_since_prev": np.where(seen, days / 365.25, np.nan).astype("float32"),
        "has_prev": seen.astype("int8"),
        "n_prev_sales": np.where(seen, end - start, 0).astype("int32"),
        "index_change_since_prev": np.where(seen, log_idx - s_idx[last], np.nan).astype("float32"),
    }


# ---------------------------------------------------------------------------
# Splits
# ---------------------------------------------------------------------------
def assign_splits(cfg: Config, mf: pd.DataFrame) -> pd.Series:
    """Label each row train | inner_valid | calib | test | none, by date only.

    train        in_history, from train_start (or calib_start - train_years) up to the inner-validation window
    inner_valid  in_history, the last ``inner_valid_months`` before calib_start (early stopping)
    calib        in_eval, calib_start <= date < test_start (conformal calibration)
    test         in_eval, test_start <= date <= test_end
    none         everything else, including older history rows that only feed past-only features
    """
    s = cfg["split"]
    calib_start, test_start = pd.Timestamp(s["calib_start"]), pd.Timestamp(s["test_start"])
    test_end = pd.Timestamp(s["test_end"]) + pd.Timedelta(days=1)
    train_start = pd.Timestamp(s["train_start"])
    if s.get("train_years"):
        train_start = max(train_start, calib_start - pd.DateOffset(years=int(s["train_years"])))
    inner_start = max(calib_start - pd.DateOffset(months=int(s["inner_valid_months"])), train_start)

    date = mf["date"].to_numpy("datetime64[ns]")
    in_hist, in_eval = mf["in_history"].to_numpy(bool), mf["in_eval"].to_numpy(bool)
    ok = np.isfinite(mf["log_index_row"].to_numpy(float)) if "log_index_row" in mf else np.ones(len(mf), bool)
    d = lambda t: np.datetime64(t, "ns")  # noqa: E731
    label = np.full(len(mf), "none", dtype=object)
    label[in_hist & ok & (date >= d(train_start)) & (date < d(inner_start))] = "train"
    label[in_hist & ok & (date >= d(inner_start)) & (date < d(calib_start))] = "inner_valid"
    label[in_eval & ok & (date >= d(calib_start)) & (date < d(test_start))] = "calib"
    label[in_eval & ok & (date >= d(test_start)) & (date < d(test_end))] = "test"
    return pd.Series(label.astype(str), index=mf.index)


# ---------------------------------------------------------------------------
# Contract 2
# ---------------------------------------------------------------------------
def build_model_features(cfg: Config, clean: pd.DataFrame, geo: pd.DataFrame,
                         epc_feats: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return ``(model_features, area_index)``. `clean` is not modified.

    Columns of `model_features`: contract 1's identifiers, every feature (``mf.attrs["feature_columns"]`` says
    which ones the model uses), ``target`` (``log(price) - log_index``), ``log_index_row`` (to convert predictions
    back to pounds) and ``split``. All feature columns are always computed; ablations only select columns.
    """
    hist_mask = clean["in_history"].to_numpy(bool)
    idx = build_area_index(cfg, clean.loc[hist_mask])

    mf = clean.copy(deep=False)
    # Street key "STREET|DISTRICT". A sale with no street name falls into the district's "|DISTRICT" group, so the
    # key is never null (the export step takes the most common street key per postcode).
    mf["street"] = (mf["street"].astype("string").fillna("") + "|" + mf["district"].astype("string")).astype(str)
    pt = mf["property_type"].astype("string")
    mf["postcode_type"] = (mf["postcode"].astype("string") + "|" + pt).astype(str)
    mf["sector_type"] = (mf["sector"].astype("string") + "|" + pt).astype(str)
    st = static_features(mf, cfg)
    for col in st.columns:
        mf[col] = st[col]

    log_index_row = lookup_log_index(idx, mf) if cfg["index"]["use"] else np.zeros(len(mf))
    mf["log_index_row"] = log_index_row
    mf["log_index"] = log_index_row.astype("float32")

    # Premium of each sale over its local index: the quantity the area and repeat-sale features average.
    value = np.log(mf["price"].to_numpy(float)) - log_index_row
    for name, arr in _level_features(mf, value, hist_mask, cfg).items():
        mf[name] = arr
    mf = mf.drop(columns=["postcode_type", "sector_type"])
    for name, arr in _previous_sale_features(mf, value, hist_mask, cfg).items():
        mf[name] = arr

    imd = geo.set_index("postcode")[IMD_FEATURES].reindex(mf["postcode"])
    for col in IMD_FEATURES:
        mf[col] = imd[col].to_numpy().astype("float32")

    use = epc_feats is not None and use_epc(cfg)
    if use:
        e = epc_feats[["transaction_id", *EPC_FEATURES]].drop_duplicates("transaction_id").set_index("transaction_id")
        e = e.reindex(mf["transaction_id"])
        for col in EPC_FEATURES:
            mf[col] = e[col].to_numpy().astype("float32") if col != "epc_matched" else e[col].to_numpy()
        mf["epc_matched"] = mf["epc_matched"].fillna(0).astype("int8")

    mf["target"] = value
    mf["split"] = assign_splits(cfg, mf)
    mf.attrs["feature_columns"] = feature_columns(cfg, use)
    return mf, idx
