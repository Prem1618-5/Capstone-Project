"""The fair-value engine: estimator + conformal intervals + conversion back to pounds.

Contract 4 (predict interface): a property profile goes in; a point estimate and
80% / 90% bounds come out (columns pred, lo80, hi80, lo90, hi90).
"""

from __future__ import annotations

import gc
import gzip
import json
import logging
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from fairvalue.config import Config
from fairvalue.models.conformal import ConformalCalibrator
from fairvalue.models.estimators import LGBMModel, make_estimator

log = logging.getLogger(__name__)


class FairValueModel:
    def __init__(self, cfg: Config, features: list[str]):
        self.cfg = cfg
        self.features = features
        self.estimator = make_estimator(cfg, features)
        c = cfg["conformal"]
        self.calibrator = ConformalCalibrator(c["levels"], c["method"], c["group_by"], seed=cfg["seed"])

    # -- training ----------------------------------------------------------
    def fit(self, mf: pd.DataFrame) -> FairValueModel:
        # Copy only the columns estimators use: the full table is several GB with 30 years of history.
        cols = list(dict.fromkeys([*self.features, "target", "price", "date", "district", "lad", "property_type",
                                   "log_index_row", *self.calibrator.group_by]))
        cols = [c for c in cols if c in mf.columns]
        train = mf.loc[mf["split"] == "train", cols]
        valid = mf.loc[mf["split"] == "inner_valid", cols]
        cap = self.cfg["model"].get("max_train_rows")
        if cap and len(train) > cap:
            train = train.sample(int(cap), random_state=self.cfg["seed"])
        log.info("Fitting %s on %d rows (+%d validation)", self.estimator.name, len(train), len(valid))
        if isinstance(self.estimator, LGBMModel):
            self.estimator.fit(train, valid, refit=self.cfg["model"].get("refit", True))
        else:
            self.estimator.fit(train, valid)
        del train, valid
        gc.collect()
        calib = mf.loc[mf["split"] == "calib", cols]
        self.calibrator.fit(calib, self.estimator.predict(calib))
        return self

    # -- prediction --------------------------------------------------------
    def to_price(self, y: np.ndarray, log_index: np.ndarray) -> np.ndarray:
        if self.cfg["model"]["target"] == "log":
            return np.exp(y + log_index)
        return np.clip(y, 0.05, None) * np.exp(log_index)

    def predict_frame(self, df: pd.DataFrame) -> pd.DataFrame:
        yhat = self.estimator.predict(df)
        li = df["log_index_row"].to_numpy(float)
        out = pd.DataFrame({"pred": self.to_price(yhat, li)}, index=df.index)
        for lv in self.calibrator.levels:
            q = self.calibrator.half_width(df, lv, yhat=yhat)
            tag = int(round(lv * 100))
            out[f"lo{tag}"] = self.to_price(yhat - q, li)
            out[f"hi{tag}"] = self.to_price(yhat + q, li)
        return out

    def explain(self, df: pd.DataFrame, top: int = 8) -> list[list[dict]]:
        """Per-row top feature contributions, expressed as % effect on price (log target)."""
        if not isinstance(self.estimator, LGBMModel):
            return [[] for _ in range(len(df))]
        contrib = self.estimator.contributions(df).drop(columns="bias")
        res = []
        for _, row in contrib.iterrows():
            top_feats = row.abs().sort_values(ascending=False).head(top).index
            res.append([{"feature": f, "effect_pct": float(np.expm1(row[f]) * 100)} for f in top_feats])
        return res

    # -- persistence -------------------------------------------------------
    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        if isinstance(self.estimator, LGBMModel):
            with gzip.open(directory / "lgbm_model.txt.gz", "wt", encoding="utf-8") as fh:
                fh.write(self.estimator.booster.model_to_string())
            est = None
        else:
            est = self.estimator
        meta = {"features": self.features, "family": self.cfg["model"]["family"],
                "target": self.cfg["model"]["target"], "index_use": self.cfg["index"]["use"],
                "conformal": self.calibrator.to_dict(),
                "best_iteration": getattr(self.estimator, "best_iteration", None)}
        (directory / "model_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        if est is not None:
            with open(directory / "estimator.pkl", "wb") as fh:
                pickle.dump(est, fh)

    @classmethod
    def load(cls, directory: Path, cfg: Config) -> FairValueModel:
        import lightgbm as lgb

        meta = json.loads((directory / "model_meta.json").read_text(encoding="utf-8"))
        cfg = cfg.with_overrides({"model.family": meta["family"], "model.target": meta["target"],
                                  "index.use": meta["index_use"]})
        obj = cls(cfg, meta["features"])
        if meta["family"] == "lgbm":
            with gzip.open(directory / "lgbm_model.txt.gz", "rt", encoding="utf-8") as fh:
                obj.estimator.booster = lgb.Booster(model_str=fh.read())
            obj.estimator.best_iteration = meta.get("best_iteration")
        else:
            with open(directory / "estimator.pkl", "rb") as fh:
                obj.estimator = pickle.load(fh)
        obj.calibrator = ConformalCalibrator.from_dict(meta["conformal"])
        return obj
