"""Investment optimizer (contract 5): budget, property types and weights in;
ranked options, trade-offs and caveats out.

It is multi-criteria, constraint-based decision support - not a forecaster and
not financial advice. Because UK open data has no listings, it ranks *areas and
property profiles* (postcode district x property type), not specific homes.

How it works:

1. Every criterion is turned into a 0-1 score by percentile rank across all
   catchment rows of the selected property types. Ranking against the whole
   catchment (not just affordable rows) means a score never changes merely
   because the budget changed.
       appreciation  - historical annual growth of the local index (higher is better)
       yield         - mid gross yield (higher is better)
       neighbourhood - IoD 2025, less deprived is better
       stability     - minus the volatility of annual growth (steadier is better)
2. total score = sum(weight x score); weights are normalised to sum to 1.
3. Hard constraints filter the candidates (budget, distance, deprivation, evidence).
4. Diagnostics: a Pareto flag (no other option is at least as good on every
   criterion and better on one) and a robustness share (how often the option stays
   in the top N when the weights are randomly nudged).
5. Optional portfolio mode picks several options under one total budget with a
   small integer programme (scipy.optimize.milp).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

CRITERIA = ["appreciation", "yield", "neighbourhood", "stability"]
TYPE_NAMES = {"D": "Detached", "S": "Semi-detached", "T": "Terraced", "F": "Flat/maisonette"}

CAVEATS = [
    "Decision-support information, not financial advice.",
    "Options are areas and property profiles (postcode district x type), not specific listings.",
    "Gross yield excludes buying costs, service charges, maintenance, voids, tax and mortgage costs.",
    "Appreciation and volatility describe the past; they are not a forecast.",
    "Rents are ONS area-level guides by local authority, not quality-adjusted.",
    "Land value is shown as context only and never enters the score.",
]
ALWAYS_CHECK = [
    "Check long-term flood risk for the exact address (gov.uk/check-long-term-flood-risk).",
    "Check the property's EPC rating and likely energy costs (and rules for letting below EPC E).",
    "Budget for stamp duty, legal fees and survey costs on top of the price.",
    "Gross yield ignores costs, voids, tax and finance - work out a net yield before deciding.",
    "Past growth is not a forecast; prices can fall.",
    "Rents shown are area-level; compare with local letting agents for this exact property.",
]


def _criteria_raw(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "appreciation": df["appreciation"],
        "yield": df["yield_mid"],
        "neighbourhood": df["neighbourhood_score"],
        "stability": -df["volatility"],
    }, index=df.index)


def _normalise_weights(weights: dict | None) -> dict[str, float]:
    w = {c: float((weights or {}).get(c, 1.0)) for c in CRITERIA}
    w = {c: max(v, 0.0) for c, v in w.items()}
    total = sum(w.values())
    return {c: (v / total if total > 0 else 1.0 / len(CRITERIA)) for c, v in w.items()}


def pareto_mask(scores: np.ndarray) -> np.ndarray:
    """True where no other row is >= on every column and > on at least one."""
    n = len(scores)
    keep = np.ones(n, bool)
    for i in range(n):
        ge = np.all(scores >= scores[i], axis=1)
        gt = np.any(scores > scores[i], axis=1)
        if np.any(ge & gt):
            keep[i] = False
    return keep


def robustness(scores: np.ndarray, weights: np.ndarray, top_n: int, draws: int = 200,
               concentration: float = 20.0, seed: int = 0) -> np.ndarray:
    """Share of Dirichlet weight draws (centred on the user's weights) keeping each row in the top N."""
    if len(scores) == 0:
        return np.zeros(0)
    rng = np.random.default_rng(seed)
    w = rng.dirichlet(concentration * weights + 0.05, size=draws)  # (draws, k)
    totals = scores @ w.T  # (n, draws)
    k = min(top_n, len(scores))
    top = np.argsort(-totals, axis=0)[:k]  # (k, draws)
    hits = np.zeros(len(scores))
    np.add.at(hits, top.ravel(), 1)
    return hits / draws


def solve_portfolio(cand: pd.DataFrame, total_budget: float, size: int, max_per_lad: int) -> dict:
    """Binary integer programme: maximise total score under one budget.

    maximise  sum(score_i x_i)
    subject   sum(price_i x_i) <= total_budget
              sum(x_i) <= size
              sum over each LA (x_i) <= max_per_lad, sum over each district (x_i) <= 1
              x_i in {0, 1}
    """
    if cand.empty:
        return {"status": "no_feasible_options", "options": [], "total_price": 0.0, "total_score": 0.0}
    n = len(cand)
    rows, lb, ub = [cand["price_mid"].to_numpy(float), np.ones(n)], [-np.inf, -np.inf], [total_budget, size]
    for col, cap in (("lad", max_per_lad), ("district", 1)):
        for _, idx in cand.groupby(col).indices.items():
            if len(idx) > cap:
                r = np.zeros(n)
                r[idx] = 1
                rows.append(r)
                lb.append(-np.inf)
                ub.append(cap)
    res = milp(c=-cand["total_score"].to_numpy(float), integrality=np.ones(n),
               bounds=Bounds(0, 1), constraints=LinearConstraint(np.vstack(rows), lb, ub))
    if res.x is None:
        return {"status": res.message, "options": [], "total_price": 0.0, "total_score": 0.0}
    chosen = cand.iloc[np.nonzero(res.x > 0.5)[0]].sort_values("total_score", ascending=False)
    return {"status": "optimal" if res.status == 0 else res.message,
            "options": chosen.index.tolist(),
            "total_price": float(chosen["price_mid"].sum()),
            "total_score": float(chosen["total_score"].sum())}


def _clean(v):
    """Make a value JSON-friendly (numpy -> Python, NaN/inf -> None)."""
    if isinstance(v, dict):
        return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return None if not math.isfinite(float(v)) else float(v)
    if v is pd.NA or v is None:
        return None
    return v


def _flags(r: pd.Series, vol_q75: float) -> list[str]:
    flags = []
    if r["property_type"] == "F":
        flags.append("Flats are usually leasehold: check service charge, ground rent and remaining "
                     "lease length (lease length is not in our data).")
    if r["price_mid"] > 0 and (r["hi80"] - r["lo80"]) / r["price_mid"] > 0.5:
        flags.append("Wide fair-price band: get an independent RICS survey or valuation.")
    if r["n_sales_12m"] < 30:
        flags.append(f"Thin evidence: only {int(r['n_sales_12m'])} sales in the last 12 months.")
    if np.isfinite(r["volatility"]) and r["volatility"] > vol_q75:
        flags.append("Prices here have been more volatile than most of the catchment.")
    return flags


def optimize(scorecard: pd.DataFrame, request: dict) -> dict:
    """Rank feasible (district, property type) options for a budget and weights."""
    budget = float(request["budget"])
    types = list(request.get("property_types") or ["D", "S", "T", "F"])
    weights = _normalise_weights(request.get("weights"))
    max_dist = float(request.get("max_distance_km", 50))
    min_decile = request.get("min_imd_decile")
    conservative = bool(request.get("conservative", True))
    n_results = int(request.get("n_results", 10))
    min_sales = int(request.get("min_sales", 10))

    universe = scorecard[scorecard["property_type"].astype(str).isin(types)].copy()
    raw = _criteria_raw(universe)
    scores = raw.rank(pct=True).fillna(0.5)  # missing evidence counts as neutral
    w = np.array([weights[c] for c in CRITERIA])
    universe["total_score"] = scores.to_numpy() @ w

    price_ok = (universe["hi80"] if conservative else universe["price_mid"]) <= budget
    feasible = (price_ok & universe["price_mid"].notna() & universe["yield_mid"].notna()
                & (universe["dist_km"] <= max_dist) & (universe["n_sales_12m"] >= min_sales))
    if min_decile is not None:
        feasible &= universe["imd_decile"] >= float(min_decile)
    cand = universe[feasible].sort_values("total_score", ascending=False)
    cand_scores = scores.loc[cand.index].to_numpy()

    pareto = pd.Series(pareto_mask(cand_scores), index=cand.index)
    robust = pd.Series(robustness(cand_scores, w, n_results), index=cand.index)
    vol_q75 = float(universe["volatility"].quantile(0.75)) if universe["volatility"].notna().any() else np.inf

    def option(i, rank: int | None) -> dict:
        r = cand.loc[i]
        s = scores.loc[i]
        return {
            "rank": rank, "district": r["district"], "lad": r["lad"], "lad_name": r["lad_name"],
            "property_type": r["property_type"], "property_type_name": TYPE_NAMES.get(r["property_type"]),
            **{k: r[k] for k in ["price_mid", "lo80", "hi80", "rent_lq", "rent_median", "rent_uq", "yield_low",
                                 "yield_mid", "yield_high", "appreciation", "volatility", "growth_1y",
                                 "imd_decile", "neighbourhood_score", "n_sales_12m", "lat", "lon", "dist_km"]},
            "scores": {c: s[c] for c in CRITERIA},
            "contributions": {c: weights[c] * s[c] for c in CRITERIA},
            "total_score": r["total_score"], "robustness": robust[i], "pareto": pareto[i],
            "flags": _flags(r, vol_q75),
        }

    top = cand.head(n_results)
    options = [option(i, k + 1) for k, i in enumerate(top.index)]

    portfolio = None
    if request.get("portfolio_budget"):
        sol = solve_portfolio(cand, float(request["portfolio_budget"]), int(request.get("portfolio_size", 3)),
                              int(request.get("max_per_lad", 1)))
        rank_of = {i: k + 1 for k, i in enumerate(cand.index)}
        portfolio = {**{k: v for k, v in sol.items() if k != "options"},
                     "budget": float(request["portfolio_budget"]),
                     "options": [option(i, rank_of[i]) for i in sol["options"]]}

    checks = []
    for o in options + (portfolio["options"] if portfolio else []):
        for f in o["flags"]:
            if f not in checks and not f.startswith("Thin evidence"):
                checks.append(f)
    if any(o["n_sales_12m"] < 30 for o in options):
        checks.append("Some options rest on few recent sales - treat their price bands with extra caution.")
    checks += ALWAYS_CHECK

    return _clean({
        "options": options,
        "portfolio": portfolio,
        "n_feasible": int(len(cand)),
        "n_universe": int(len(universe)),
        "weights": weights,
        "request": {"budget": budget, "property_types": types, "max_distance_km": max_dist,
                    "min_imd_decile": min_decile, "conservative": conservative, "n_results": n_results,
                    "min_sales": min_sales},
        "check_before_you_decide": checks,
        "caveats": CAVEATS,
    })
