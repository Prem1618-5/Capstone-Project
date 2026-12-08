"""Split conformal prediction intervals (rung D).

Recipe (for each nominal level, e.g. 80% and 90%):

1. On the calibration period (strictly after training, before test) compute the
   nonconformity score s_i = |y_i - yhat_i| in target space (log price relative to
   the index, so intervals are *multiplicative* in pounds).
2. q = the ceil((n + 1) * level) / n empirical quantile of the scores.
3. Interval for a new property: [yhat - q, yhat + q].

If calibration and test are exchangeable this guarantees >= `level` coverage.
House prices drift over time, so exchangeability can break - which is why we
*measure* coverage on the later test period instead of assuming it.

"Mondrian" conformal repeats the recipe inside groups (default: property type x
whether the home has a previous registered sale), so flats and first-time sales -
the hardest cases - get their own, wider intervals, and repeat sales narrower ones.

"normalized" (locally-adaptive conformal) fits a shallow cross-fitted residual-scale
model sigma(x) on the calibration split so intervals automatically widen at price
extremes (<£250k, >£1m) and central London while tightening in predictable areas,
then calibrates normalized Mondrian quantiles q_g on |y - yhat| / sigma(x).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

SCALE_CANDIDATES = [
    "pred_log_price", "dist_km", "x_km", "y_km", "property_type", "is_leasehold",
    "is_new_build", "has_saon", "paon_is_named", "has_prev", "years_since_prev", "n_prev_sales",
    "postcode_n", "postcode_type_n", "street_n", "sector_n", "sector_type_n", "imd_score",
]


def conformal_quantile(scores: np.ndarray, level: float) -> float:
    scores = np.sort(np.asarray(scores, float)[np.isfinite(scores)])
    n = len(scores)
    if n == 0:
        return float("nan")
    k = int(np.ceil((n + 1) * level))
    return float(scores[min(k, n) - 1])


class ConformalCalibrator:
    def __init__(self, levels: list[float], method: str = "mondrian", group_by: list[str] | None = None,
                 min_group: int = 200, seed: int = 42):
        self.levels = levels
        self.method = method
        self.group_by = group_by or ["property_type"]
        self.min_group = min_group
        self.seed = seed
        self.global_q: dict[float, float] = {}
        self.group_q: dict[float, dict[tuple, float]] = {}
        self.scale_features: list[str] = []
        self.scale_booster = None

    def _keys(self, df: pd.DataFrame) -> list[tuple]:
        cols = [c for c in self.group_by if c in df.columns]
        if not cols:
            return [()] * len(df)
        return list(zip(*[df[c].astype(str) for c in cols], strict=False))

    def _scale_frame(self, df: pd.DataFrame, yhat: np.ndarray | None, features: list[str]) -> pd.DataFrame:
        out = pd.DataFrame(index=df.index)
        for c in features:
            if c == "pred_log_price":
                if yhat is not None and "log_index_row" in df.columns:
                    out[c] = (np.asarray(yhat, float) + df["log_index_row"].to_numpy(float)).astype("float32")
                else:
                    out[c] = np.nan
            elif c == "property_type":
                out[c] = pd.Categorical(df[c].astype(str), categories=["D", "S", "T", "F"])
            elif c in df.columns:
                out[c] = pd.to_numeric(df[c], errors="coerce").astype("float32")
            else:
                out[c] = np.nan
        return out

    def _fit_scale(self, calib: pd.DataFrame, yhat: np.ndarray, abs_err: np.ndarray) -> np.ndarray:
        import lightgbm as lgb
        from sklearn.model_selection import KFold

        feats = [c for c in SCALE_CANDIDATES if c == "pred_log_price" or c in calib.columns]
        if len(calib) < 1000 or len(feats) < 2:
            self.scale_features = []
            self.scale_booster = None
            return np.ones(len(calib), float)
        self.scale_features = feats
        x = self._scale_frame(calib, yhat, feats)
        y_scale = np.log(np.clip(abs_err, 0.005, 2.0))
        params = {
            "objective": "regression",
            "learning_rate": 0.05,
            "num_leaves": 31,
            "max_depth": 5,
            "min_data_in_leaf": max(80, len(calib) // 500),
            "feature_fraction": 0.8,
            "lambda_l2": 5.0,
            "verbosity": -1,
            "seed": self.seed,
            "num_threads": 0,
        }
        oof = np.empty(len(calib), float)
        kf = KFold(n_splits=5, shuffle=True, random_state=self.seed)
        for tr, va in kf.split(x):
            b = lgb.train(params, lgb.Dataset(x.iloc[tr], y_scale[tr]), num_boost_round=180)
            oof[va] = b.predict(x.iloc[va])
        self.scale_booster = lgb.train(params, lgb.Dataset(x, y_scale), num_boost_round=180)
        return np.clip(np.exp(oof), 0.02, 2.0)

    def _predict_scale(self, df: pd.DataFrame, yhat: np.ndarray | None) -> np.ndarray:
        if self.scale_booster is None or not self.scale_features:
            return np.ones(len(df), float)
        x = self._scale_frame(df, yhat, self.scale_features)
        return np.clip(np.exp(self.scale_booster.predict(x)), 0.02, 2.0)

    def fit(self, calib: pd.DataFrame, yhat: np.ndarray) -> ConformalCalibrator:
        scores = np.abs(calib["target"].to_numpy(float) - yhat)
        if self.method == "normalized":
            scale = self._fit_scale(calib, yhat, scores)
            scores = scores / scale
        else:
            self.scale_features = []
            self.scale_booster = None

        for lv in self.levels:
            self.global_q[lv] = conformal_quantile(scores, lv)
            self.group_q[lv] = {}
            if self.method in ("mondrian", "normalized"):
                keys = pd.Series(self._keys(calib), index=calib.index)
                for key, idx in keys.groupby(keys).groups.items():
                    s = scores[calib.index.get_indexer(idx)]
                    if len(s) >= self.min_group:
                        self.group_q[lv][key] = conformal_quantile(s, lv)
        return self

    def half_width(self, df: pd.DataFrame, level: float, yhat: np.ndarray | None = None) -> np.ndarray:
        q = np.full(len(df), self.global_q[level])
        if self.method in ("mondrian", "normalized") and self.group_q.get(level):
            per = [self.group_q[level].get(k, self.global_q[level]) for k in self._keys(df)]
            q = np.asarray(per, float)
        if self.method == "normalized" and self.scale_booster is not None:
            q = q * self._predict_scale(df, yhat)
        return q

    def to_dict(self) -> dict:
        out = {
            "levels": self.levels, "method": self.method, "group_by": self.group_by,
            "global_q": {str(k): v for k, v in self.global_q.items()},
            "group_q": {str(lv): {"|".join(k): v for k, v in d.items()} for lv, d in self.group_q.items()},
        }
        if self.scale_booster is not None and self.scale_features:
            out["scale_features"] = self.scale_features
            out["scale_model_str"] = self.scale_booster.model_to_string()
        return out

    @classmethod
    def from_dict(cls, d: dict) -> ConformalCalibrator:
        obj = cls(d["levels"], d["method"], d["group_by"])
        obj.global_q = {float(k): v for k, v in d["global_q"].items()}
        obj.group_q = {float(lv): {tuple(k.split("|")): v for k, v in g.items()} for lv, g in d["group_q"].items()}
        if d.get("scale_model_str") and d.get("scale_features"):
            import lightgbm as lgb

            obj.scale_features = list(d["scale_features"])
            obj.scale_booster = lgb.Booster(model_str=d["scale_model_str"])
        return obj
