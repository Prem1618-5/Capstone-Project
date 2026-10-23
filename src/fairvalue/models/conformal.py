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
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def conformal_quantile(scores: np.ndarray, level: float) -> float:
    scores = np.sort(np.asarray(scores, float)[np.isfinite(scores)])
    n = len(scores)
    if n == 0:
        return float("nan")
    k = int(np.ceil((n + 1) * level))
    return float(scores[min(k, n) - 1])


class ConformalCalibrator:
    def __init__(self, levels: list[float], method: str = "mondrian", group_by: list[str] | None = None,
                 min_group: int = 200):
        self.levels = levels
        self.method = method
        self.group_by = group_by or ["property_type"]
        self.min_group = min_group
        self.global_q: dict[float, float] = {}
        self.group_q: dict[float, dict[tuple, float]] = {}

    def _keys(self, df: pd.DataFrame) -> list[tuple]:
        cols = [c for c in self.group_by if c in df.columns]
        if not cols:
            return [()] * len(df)
        return list(zip(*[df[c].astype(str) for c in cols], strict=False))

    def fit(self, calib: pd.DataFrame, yhat: np.ndarray) -> ConformalCalibrator:
        scores = np.abs(calib["target"].to_numpy(float) - yhat)
        for lv in self.levels:
            self.global_q[lv] = conformal_quantile(scores, lv)
            self.group_q[lv] = {}
            if self.method == "mondrian":
                keys = pd.Series(self._keys(calib), index=calib.index)
                for key, idx in keys.groupby(keys).groups.items():
                    s = scores[calib.index.get_indexer(idx)]
                    if len(s) >= self.min_group:
                        self.group_q[lv][key] = conformal_quantile(s, lv)
        return self

    def half_width(self, df: pd.DataFrame, level: float) -> np.ndarray:
        q = np.full(len(df), self.global_q[level])
        if self.method == "mondrian" and self.group_q.get(level):
            per = [self.group_q[level].get(k, self.global_q[level]) for k in self._keys(df)]
            q = np.asarray(per, float)
        return q

    def to_dict(self) -> dict:
        return {
            "levels": self.levels, "method": self.method, "group_by": self.group_by,
            "global_q": {str(k): v for k, v in self.global_q.items()},
            "group_q": {str(lv): {"|".join(k): v for k, v in d.items()} for lv, d in self.group_q.items()},
        }

    @classmethod
    def from_dict(cls, d: dict) -> ConformalCalibrator:
        obj = cls(d["levels"], d["method"], d["group_by"])
        obj.global_q = {float(k): v for k, v in d["global_q"].items()}
        obj.group_q = {float(lv): {tuple(k.split("|")): v for k, v in g.items()} for lv, g in d["group_q"].items()}
        return obj
