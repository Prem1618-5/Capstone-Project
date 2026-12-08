"""Model families behind one small interface: fit(train, valid) / predict(df).

* area_median - median price of the same postcode district and property type over
                the last two training years (the "naive" baseline to beat);
* ridge       - linear (hedonic) regression on the same features, one-hot type/LAD;
* hgb         - scikit-learn HistGradientBoosting (a second tree family);
* lgbm        - LightGBM gradient-boosted trees (rung A / B / C main model).

All except area_median learn the configured target (log or raw, relative to the
local index when rung B is on); `predict` always returns values in target space.
"""

from __future__ import annotations

import gc
import logging

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from fairvalue.config import Config

log = logging.getLogger(__name__)


class AreaMedian:
    """Median price by (district, type), falling back to (LAD, type) and (type)."""

    name = "area_median"

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.tables: list[tuple[list[str], pd.Series]] = []

    def fit(self, train: pd.DataFrame, valid: pd.DataFrame | None = None) -> AreaMedian:
        d = pd.concat([train, valid]) if valid is not None else train
        recent = d[d["date"] >= d["date"].max() - pd.DateOffset(years=2)]
        recent = recent.assign(ptype=recent["property_type"].astype(str))
        for keys in (["district", "ptype"], ["lad", "ptype"], ["ptype"]):
            self.tables.append((keys, recent.groupby(keys)["price"].median()))
        return self

    def predict_price(self, df: pd.DataFrame) -> np.ndarray:
        out = np.full(len(df), np.nan)
        q = df.assign(ptype=df["property_type"].astype(str))
        for keys, table in self.tables:
            idx = pd.MultiIndex.from_frame(q[keys]) if len(keys) > 1 else q[keys[0]]
            vals = table.reindex(idx).to_numpy(dtype=float)
            out = np.where(np.isnan(out), vals, out)
        return out

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Target-space prediction so the baseline plugs into the same harness."""
        p = self.predict_price(df)
        if self.cfg["model"]["target"] == "log":
            return np.log(p) - df["log_index_row"].to_numpy(float)
        return p / np.exp(df["log_index_row"].to_numpy(float))


class SklearnModel:
    def __init__(self, cfg: Config, features: list[str], family: str):
        self.cfg, self.features, self.name = cfg, features, family
        self.model: Pipeline | None = None

    def _build(self) -> Pipeline:
        cats = [c for c in ["property_type", "lad"] if c in self.features or c == "lad"]
        nums = [c for c in self.features if c not in cats]
        if self.name == "ridge":
            pre = ColumnTransformer([
                ("num", make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler()), nums),
                ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=50), cats),
            ])
            return Pipeline([("pre", pre), ("reg", Ridge(alpha=1.0))])
        pre = ColumnTransformer([
            ("num", "passthrough", nums),
            ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=50, sparse_output=False), cats),
        ])
        hgb = HistGradientBoostingRegressor(max_iter=600, learning_rate=0.1, max_leaf_nodes=127,
                                            early_stopping=True, validation_fraction=0.05,
                                            random_state=self.cfg["seed"])
        return Pipeline([("pre", pre), ("reg", hgb)])

    def _x(self, df: pd.DataFrame) -> pd.DataFrame:
        x = df[[c for c in self.features if c != "lad"] + ["lad"]].copy()
        x["property_type"] = x["property_type"].astype(str)
        x["lad"] = x["lad"].astype(str)
        return x

    def fit(self, train: pd.DataFrame, valid: pd.DataFrame | None = None) -> SklearnModel:
        d = pd.concat([train, valid]) if valid is not None else train
        self.model = self._build().fit(self._x(d), d["target"].to_numpy(float))
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        return self.model.predict(self._x(df))


class LGBMModel:
    name = "lgbm"

    def __init__(self, cfg: Config, features: list[str]):
        self.cfg, self.features = cfg, features
        self.booster: lgb.Booster | None = None
        self.best_iteration: int | None = None

    def params(self) -> dict:
        p = dict(self.cfg["model"]["lgbm"])
        p.pop("num_boost_round", None)
        p.pop("early_stopping_rounds", None)
        p.setdefault("objective", "regression")
        p.update(metric="l1", verbosity=-1, seed=self.cfg["seed"],
                 num_threads=0, deterministic=False)
        return p

    def fit(self, train: pd.DataFrame, valid: pd.DataFrame | None = None, refit: bool = True) -> LGBMModel:
        m = self.cfg["model"]["lgbm"]
        dtrain = lgb.Dataset(train[self.features], train["target"].to_numpy(float))
        if valid is not None and len(valid):
            dvalid = lgb.Dataset(valid[self.features], valid["target"].to_numpy(float), reference=dtrain)
            booster = lgb.train(self.params(), dtrain, num_boost_round=m["num_boost_round"], valid_sets=[dvalid],
                                callbacks=[lgb.early_stopping(m["early_stopping_rounds"], verbose=False)])
            self.best_iteration = booster.best_iteration or m["num_boost_round"]
            log.info("LightGBM early stopping at %d rounds", self.best_iteration)
            if refit:
                # Refit on train + inner validation so the most recent months are learned too.
                del booster, dtrain, dvalid
                gc.collect()
                both = pd.concat([train[self.features + ["target"]], valid[self.features + ["target"]]])
                dall = lgb.Dataset(both[self.features], both["target"].to_numpy(float))
                del both
                booster = lgb.train(self.params(), dall, num_boost_round=int(self.best_iteration * 1.05))
        else:
            self.best_iteration = m["num_boost_round"]
            booster = lgb.train(self.params(), dtrain, num_boost_round=self.best_iteration)
        self.booster = booster
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        return self.booster.predict(df[self.features])

    def contributions(self, df: pd.DataFrame) -> pd.DataFrame:
        """TreeSHAP contributions in target space (one column per feature + bias)."""
        contrib = self.booster.predict(df[self.features], pred_contrib=True)
        return pd.DataFrame(contrib, columns=[*self.features, "bias"], index=df.index)

    def feature_importance(self) -> pd.Series:
        imp = self.booster.feature_importance(importance_type="gain")
        return pd.Series(imp / imp.sum(), index=self.features).sort_values(ascending=False)


def make_estimator(cfg: Config, features: list[str]):
    family = cfg["model"]["family"]
    if family == "area_median":
        return AreaMedian(cfg)
    if family in ("ridge", "hgb"):
        return SklearnModel(cfg, features, family)
    if family == "lgbm":
        return LGBMModel(cfg, features)
    raise ValueError(f"Unknown model family {family!r}")
