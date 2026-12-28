"""Three ways to score a panel row. Each has `fit` and `score`; a higher score ranks earlier."""

from __future__ import annotations

from typing import Any, Protocol

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

INVESTIGATION = "open_investigation"
SEED = 7


class Model(Protocol):
    def fit(self, rows: pd.DataFrame, label: np.ndarray, weight: np.ndarray) -> Model: ...
    def score(self, rows: pd.DataFrame) -> np.ndarray: ...


class Threshold:
    """The peer z-score itself. With investigations, an open one adds a fixed bonus."""

    def __init__(self, features: list[str], bonus: float = 0.0) -> None:
        self.bonus = bonus if INVESTIGATION in features else 0.0

    def fit(self, rows: pd.DataFrame, label: np.ndarray, weight: np.ndarray) -> Threshold:
        return self

    def score(self, rows: pd.DataFrame) -> np.ndarray:
        z = rows["z_vs_peers"].to_numpy(np.float64)
        return z + self.bonus * rows[INVESTIGATION].to_numpy(np.float64) if self.bonus else z


class Logistic:
    """Logistic regression on log counts, with one intercept per component group."""

    COUNTS = ("n_new", "n_prev_3", "n_prev_12", "total_complaints_vehicle")

    def __init__(self, features: list[str], alpha: float = 1.0) -> None:
        self.features, self.alpha = features, alpha

    def _numbers(self, rows: pd.DataFrame) -> np.ndarray:
        columns = []
        for name in self.features:
            x = rows[name].to_numpy(np.float32)
            if name in self.COUNTS:
                x = np.log1p(x)
            elif name == "z_vs_peers":
                x = np.sign(x) * np.log1p(np.abs(x))
            columns.append(x)
        return np.column_stack(columns)

    def _matrix(self, rows: pd.DataFrame) -> np.ndarray:
        groups = np.eye(self.n_groups, dtype=np.float32)[rows["component"].to_numpy()]
        return np.hstack([self.scaler.transform(self._numbers(rows)), groups])

    def fit(self, rows: pd.DataFrame, label: np.ndarray, weight: np.ndarray) -> Logistic:
        self.n_groups = int(rows["component"].max()) + 1
        self.scaler = StandardScaler().fit(self._numbers(rows))
        self.model = LogisticRegression(alpha=self.alpha, max_iter=300)
        self.model.fit(self._matrix(rows), label, sample_weight=weight)
        return self

    def score(self, rows: pd.DataFrame) -> np.ndarray:
        return self.model.decision_function(self._matrix(rows))


class Boosting:
    """LightGBM on the same columns, with the component group as a category."""

    def __init__(self, features: list[str], **params: Any) -> None:
        self.features, self.params = [*features, "component"], params

    def fit(self, rows: pd.DataFrame, label: np.ndarray, weight: np.ndarray) -> Boosting:
        params = {
            "objective": "binary", "learning_rate": 0.05, "seed": SEED, "verbosity": -1,
            "num_threads": 4, "deterministic": True, "force_row_wise": True, "max_bin": 127,
            **self.params,
        }  # fmt: skip
        rounds = params.pop("rounds", 200)
        data = lgb.Dataset(
            rows[self.features], label, weight=weight, categorical_feature=["component"]
        )
        self.model = lgb.train(params, data, num_boost_round=rounds)
        return self

    def score(self, rows: pd.DataFrame) -> np.ndarray:
        return np.asarray(self.model.predict(rows[self.features], raw_score=True))


METHODS: dict[str, Any] = {
    "threshold": Threshold,
    "logistic": Logistic,
    "boosting": Boosting,
}
