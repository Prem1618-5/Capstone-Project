"""Local price index (contract 3: area_index), built from past data only.

For each local authority (LAD), property type and month m, the index level is the
median log price of sales in the trailing window [m-lag-W, m-lag-1], where `lag`
models the delay before a sale appears in the registry. Small cells are shrunk
towards "LAD median of all types + that LAD's long-run type premium":

    log_index = (n * cell_median + K * prior) / (n + K)

Because month m only ever sees months < m - lag, the index cannot leak the future.
tests/test_leakage.py checks this by corrupting future prices and confirming the
past index does not move.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from fairvalue.config import Config

ALL = "ALL"  # pseudo-LAD used as a catchment-wide fallback


def month_id(period: pd.Series) -> np.ndarray:
    """Period[M] -> integer months since year 0 (fast arithmetic for windows)."""
    p = pd.PeriodIndex(period, freq="M") if not isinstance(period, pd.PeriodIndex) else period
    return (p.year * 12 + p.month - 1).to_numpy()


def id_to_period(ids: np.ndarray) -> pd.PeriodIndex:
    ids = np.asarray(ids)
    return pd.PeriodIndex.from_fields(year=ids // 12, month=ids % 12 + 1, freq="M")


def _trailing_medians(m_ids: np.ndarray, values: np.ndarray, targets: np.ndarray, lo_off: int, hi_off: int):
    """Median and count of `values` whose month lies in [t - lo_off, t - hi_off] for each target t."""
    order = np.argsort(m_ids, kind="stable")
    m_sorted, v_sorted = m_ids[order], values[order]
    lo = np.searchsorted(m_sorted, targets - lo_off, side="left")
    hi = np.searchsorted(m_sorted, targets - hi_off, side="right")
    med = np.full(len(targets), np.nan)
    cnt = hi - lo
    for i in np.nonzero(cnt > 0)[0]:
        med[i] = np.median(v_sorted[lo[i]:hi[i]])
    return med, cnt


def _trailing_mean_of(series_ids: np.ndarray, series_vals: np.ndarray, targets: np.ndarray, lo_off: int, hi_off: int):
    """Mean of a monthly series over [t - lo_off, t - hi_off] using cumulative sums."""
    order = np.argsort(series_ids)
    ids, vals = series_ids[order], series_vals[order]
    csum = np.concatenate([[0.0], np.cumsum(vals)])
    lo = np.searchsorted(ids, targets - lo_off, side="left")
    hi = np.searchsorted(ids, targets - hi_off, side="right")
    n = hi - lo
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, (csum[hi] - csum[lo]) / n, np.nan)


def build_area_index(cfg: Config, sales: pd.DataFrame, extra_months: int = 1) -> pd.DataFrame:
    """Return the monthly index for every (LAD, property type), plus an ALL-LAD fallback.

    `sales` needs columns: lad, property_type, month (Period[M]), price.
    """
    ic, lag = cfg["index"], int(cfg["features"]["as_of_lag_months"])
    W, K, T = int(ic["window_months"]), float(ic["shrink_k"]), int(ic["type_offset_window"])
    lo_short, hi_short = lag + W, lag + 1
    lo_long = lag + T

    d = sales[["lad", "property_type", "month", "price"]].dropna()
    d = d[d["price"] > 0]
    mids = month_id(d["month"])
    logp = np.log(d["price"].to_numpy(float))
    lad = d["lad"].astype(str).to_numpy()
    ptype = d["property_type"].astype(str).to_numpy()
    types = sorted(set(ptype))
    targets = np.arange(mids.min(), mids.max() + 1 + extra_months)

    # Monthly medians per (lad, type) and per lad - used for the long-run type premium.
    monthly = pd.DataFrame({"lad": lad, "t": ptype, "m": mids, "y": logp})
    cell_m = monthly.groupby(["lad", "t", "m"])["y"].median()
    lad_m = monthly.groupby(["lad", "m"])["y"].median()

    # Pre-group indices by LAD once so each iteration only touches its own rows instead of scanning 6M+ rows.
    lad_order = np.argsort(lad, kind="mergesort")
    lad_sorted = lad[lad_order]
    m_sorted, y_sorted, t_sorted = mids[lad_order], logp[lad_order], ptype[lad_order]
    uniq_lads, starts, counts = np.unique(lad_sorted, return_index=True, return_counts=True)
    lad_slices = {a: slice(int(s), int(s + c)) for a, s, c in zip(uniq_lads, starts, counts, strict=True)}

    out = []
    for area in list(uniq_lads) + [ALL]:
        if area == ALL:
            a_m, a_y, a_t = mids, logp, ptype
            lad_series = monthly.groupby("m")["y"].median()
        else:
            sl = lad_slices[area]
            a_m, a_y, a_t = m_sorted[sl], y_sorted[sl], t_sorted[sl]
            lad_series = lad_m.loc[area]
        la_med, la_n = _trailing_medians(a_m, a_y, targets, lo_short, hi_short)
        la_med = pd.Series(la_med).ffill().to_numpy()  # an empty window reuses last known level
        for t in types:
            ts = a_t == t
            cell_med, n = _trailing_medians(a_m[ts], a_y[ts], targets, lo_short, hi_short)
            if area == ALL:
                cell_series = monthly[monthly["t"] == t].groupby("m")["y"].median()
            else:
                try:
                    cell_series = cell_m.loc[(area, t)]
                except KeyError:
                    cell_series = pd.Series(dtype=float)
            diff = (cell_series - lad_series.reindex(cell_series.index)).dropna()
            if len(diff):
                offset = _trailing_mean_of(diff.index.to_numpy(), diff.to_numpy(), targets, lo_long, hi_short)
                # Before any past premium is known, assume none (filling from later data would leak).
                offset = pd.Series(offset).ffill().fillna(0.0).to_numpy()
            else:
                offset = np.zeros(len(targets))
            prior = la_med + offset
            cell_med = np.where(n > 0, cell_med, prior)
            log_index = (n * cell_med + K * prior) / (n + K)
            out.append(pd.DataFrame({"lad": area, "property_type": t, "month_id": targets,
                                     "log_index": log_index, "n_window": n}))
    idx = pd.concat(out, ignore_index=True)
    idx["log_index"] = idx.groupby(["lad", "property_type"])["log_index"].ffill()
    idx["month"] = id_to_period(idx["month_id"].to_numpy())
    base = idx.groupby(["lad", "property_type"])["log_index"].transform("first")
    idx["index"] = 100 * np.exp(idx["log_index"] - base)
    return idx


def lookup_log_index(idx: pd.DataFrame, rows: pd.DataFrame, cfg: Config | None = None,
                     month_col: str = "month", freeze_month_id: int | None = None) -> np.ndarray:
    """Log index for each row's (lad, property_type, month); falls back to the ALL index.

    Months after the last index month are clamped to it (no extrapolation).
    `freeze_month_id` caps the month used, which simulates a model frozen at a date.
    """
    m = month_id(rows[month_col])
    max_m = int(idx["month_id"].max())
    m = np.minimum(m, max_m)
    if freeze_month_id is not None:
        m = np.minimum(m, freeze_month_id)
    key = pd.DataFrame({"lad": rows["lad"].astype(str).to_numpy(),
                        "property_type": rows["property_type"].astype(str).to_numpy(), "month_id": m})
    table = idx.set_index(["lad", "property_type", "month_id"])["log_index"]
    vals = np.array(table.reindex(pd.MultiIndex.from_frame(key)).to_numpy(), dtype=float)
    missing = np.isnan(vals)
    if missing.any():
        key_all = key.loc[missing].assign(lad=ALL)
        vals[missing] = table.reindex(pd.MultiIndex.from_frame(key_all)).to_numpy()
    return vals


def growth_stats(idx: pd.DataFrame, years: int = 5) -> pd.DataFrame:
    """Historical appreciation and volatility per (LAD, type) from the index.

    appreciation = mean annual log change over the last `years`;
    volatility   = std of 12-month log changes over the same span.
    These are historical descriptions, not forecasts.
    """
    rows = []
    for (lad, t), g in idx.dropna(subset=["log_index"]).groupby(["lad", "property_type"]):
        s = g.set_index("month_id")["log_index"].sort_index()
        last = s.index.max()
        window = s.loc[last - 12 * years: last]
        yoy = (window - s.reindex(window.index - 12).to_numpy()).dropna()
        if len(yoy) < 12:
            continue
        rows.append({"lad": lad, "property_type": t,
                     "appreciation": float(np.expm1((s.loc[last] - s.get(last - 12 * years, np.nan)) / years)),
                     "volatility": float(yoy.std()),
                     "growth_1y": float(np.expm1(s.loc[last] - s.get(last - 12, np.nan)))})
    return pd.DataFrame(rows)
