"""Rank each month's rows, keep a short list, and count how many alerts came before a recall.

`tune` picks settings on the validation years and freezes them. `final` scores the test years once:
it needs FINAL=1 and refuses to run a second time.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from radar.labels import HORIZON, split_bounds
from radar.models import INVESTIGATION, METHODS, SEED
from radar.panel import FEATURES, PANEL_PATH, month_start

ALERTS_PER_MONTH = 50
REPEAT_MONTHS = 6
NEGATIVE_SHARE = 0.2  # of recall-free training rows kept, weighted back up
BOOTSTRAPS = 2000
RESULTS = Path("results")
FROZEN = RESULTS / "frozen.json"
FINAL_LOG = RESULTS / "final_runs.jsonl"
FEATURE_SETS = {
    "with_investigations": FEATURES,
    "without_investigations": [f for f in FEATURES if f != INVESTIGATION],
}
GRID: dict[str, list[dict[str, Any]]] = {
    "threshold": [{"bonus": b} for b in (0.0, 1.0, 2.0, 4.0, 8.0, 1000.0)],
    "logistic": [{"alpha": a} for a in (1000.0, 10.0, 0.1)],
    "boosting": [
        {"num_leaves": leaves, "min_data_in_leaf": 500, "rounds": rounds}
        for leaves in (15, 63)
        for rounds in (150, 400)
    ],
}


def read_split(name: str) -> pd.DataFrame:
    first, last = split_bounds(name)
    return pd.read_parquet(PANEL_PATH, filters=[("as_of", ">=", first), ("as_of", "<=", last)])


def training_sample(rows: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    """Every row before a recall and a fixed share of the others, with weights that undo it."""
    positive = rows["recall_next_6m"].to_numpy() == 1
    keep = positive | (np.random.default_rng(SEED).random(len(rows)) < NEGATIVE_SHARE)
    weight = np.where(positive, 1.0, 1 / NEGATIVE_SHARE)[keep]
    return rows[keep].reset_index(drop=True), weight


def monthly_alerts(
    rows: pd.DataFrame, score: np.ndarray, size: int = ALERTS_PER_MONTH
) -> pd.DataFrame:
    """The top rows each month. A pair already on the list in the last 6 months is passed over,
    so every method gets the same number of alerts."""
    frame = rows[["as_of", "vehicle", "component", "n_new", "recall_next_6m", "recall_on"]]
    frame = frame.assign(score=score)
    order = ["as_of", "score", "n_new", "vehicle", "component"]
    frame = frame.sort_values(order, ascending=[True, False, False, True, True])
    # Only pairs alerted in the last 5 months can be passed over, so this many rows are enough.
    head = frame.groupby("as_of", sort=False).head(size * REPEAT_MONTHS)
    last: dict[tuple[int, int], int] = {}
    kept: list[int] = []
    month, count = -1, 0
    for i, (as_of, vehicle, component) in enumerate(
        zip(head["as_of"], head["vehicle"], head["component"], strict=True)
    ):
        if as_of != month:
            month, count = as_of, 0
        pair = (vehicle, component)
        if count == size or as_of - last.get(pair, -REPEAT_MONTHS) < REPEAT_MONTHS:
            continue
        last[pair] = as_of
        kept.append(i)
        count += 1
    alerts = head.iloc[kept].reset_index(drop=True)
    alerts["rank"] = alerts.groupby("as_of").cumcount() + 1
    day = pd.to_datetime([month_start(m) for m in alerts["as_of"]])
    hit = alerts["recall_next_6m"] == 1
    alerts["warning_days"] = (pd.to_datetime(alerts["recall_on"]) - day).dt.days.where(hit)
    return alerts


def recalled_pairs(rows: pd.DataFrame) -> pd.DataFrame:
    """Vehicle and component pairs whose recall some row of the split could have come before."""
    positive = rows.loc[rows["recall_next_6m"] == 1, ["vehicle", "component", "recall_on"]]
    return positive.drop_duplicates(["vehicle", "component"]).reset_index(drop=True)


def caught(alerts: pd.DataFrame, recalled: pd.DataFrame) -> pd.DataFrame:
    """Each recalled pair with the longest warning it got, or none."""
    hits = alerts[alerts["recall_next_6m"] == 1]
    warning = hits.groupby(["vehicle", "component"], as_index=False)["warning_days"].max()
    return recalled.merge(warning, how="left", on=["vehicle", "component"])


def _weighted_median(values: np.ndarray, weights: np.ndarray) -> float:
    if weights.sum() == 0:
        return float("nan")
    order = np.argsort(values)
    running = np.cumsum(weights[order])
    return float(values[order][np.searchsorted(running, running[-1] / 2)])


def _ratio(part: np.ndarray, whole: np.ndarray) -> float:
    return float(part.sum()) / max(float(whole.sum()), 1.0)


def bootstrap(
    lists: dict[str, pd.DataFrame], recalled: pd.DataFrame, baseline: str
) -> dict[str, dict[str, list[float]]]:
    """95% intervals from resampling whole vehicles, the same draw for every method."""
    everyone = pd.concat([recalled["vehicle"], *[a["vehicle"] for a in lists.values()]])
    vehicles = np.unique(everyone)
    rng = np.random.default_rng(SEED)
    draws: dict[str, dict[str, list[float]]] = {
        name: {"precision": [], "recall": [], "median_warning_days": []} for name in lists
    }
    parts = {}
    for name, alerts in lists.items():
        got = caught(alerts, recalled)
        found = got["warning_days"].notna().to_numpy()
        parts[name] = (
            np.searchsorted(vehicles, alerts["vehicle"]),
            alerts["recall_next_6m"].to_numpy(),
            np.searchsorted(vehicles, got["vehicle"]),
            found,
            got["warning_days"].to_numpy()[found],
        )
    for _ in range(BOOTSTRAPS):
        times = np.bincount(rng.integers(0, len(vehicles), len(vehicles)), minlength=len(vehicles))
        for name, (alert_at, hit, recall_at, found, warning) in parts.items():
            w, r = times[alert_at], times[recall_at]
            draws[name]["precision"].append(_ratio(w[hit == 1], w))
            draws[name]["recall"].append(_ratio(r[found], r))
            draws[name]["median_warning_days"].append(_weighted_median(warning, r[found]))
    result = {
        name: {m: [float(q) for q in np.nanpercentile(v, [2.5, 97.5])] for m, v in d.items()}
        for name, d in draws.items()
    }
    for name in lists:
        gain = np.subtract(draws[name]["precision"], draws[baseline]["precision"])
        result[name]["precision_gain_over_threshold"] = [
            float(q) for q in np.percentile(gain, [2.5, 97.5])
        ]
    return result


def measure(alerts: pd.DataFrame, recalled: pd.DataFrame) -> dict[str, Any]:
    hits = int(alerts["recall_next_6m"].sum())
    got = caught(alerts, recalled)["warning_days"].dropna()
    return {
        "alerts": len(alerts),
        "correct": hits,
        "precision": hits / len(alerts),
        "false_alarms_per_correct": (len(alerts) - hits) / hits if hits else None,
        "recalled_pairs": len(recalled),
        "recalled_pairs_caught": len(got),
        "recall": len(got) / len(recalled),
        "median_warning_days": float(got.median()) if len(got) else None,
    }


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n")


def tune() -> None:
    """Try each setting on the validation years. Finished settings are kept, so it can resume."""
    path = RESULTS / "validation.json"
    done: list[dict[str, Any]] = json.loads(path.read_text()) if path.exists() else []
    seen = {(r["method"], r["features"], json.dumps(r["params"])) for r in done}
    train, weight = training_sample(read_split("train"))
    label = train["recall_next_6m"].to_numpy()
    rows = read_split("validate")
    recalled = recalled_pairs(rows)
    for method, settings in GRID.items():
        for name, features in FEATURE_SETS.items():
            for params in settings:
                if (method, name, json.dumps(params)) in seen:
                    continue
                if method == "threshold" and name.startswith("without") and params["bonus"]:
                    continue
                started = time.time()
                model = METHODS[method](features, **params).fit(train, label, weight)
                metrics = measure(monthly_alerts(rows, model.score(rows)), recalled)
                metrics["base_rate"] = float(rows["recall_next_6m"].mean())
                done.append({"method": method, "features": name, "params": params, **metrics,
                             "seconds": round(time.time() - started, 1)})  # fmt: skip
                write_json(path, done)
                print(method, name, params, f"{metrics['precision']:.4f}", flush=True)
    frozen: dict[str, dict[str, Any]] = {}
    for result in done:
        best = frozen.setdefault(result["method"], {}).get(result["features"])
        if best is None or result["precision"] > best["precision"]:
            frozen[result["method"]][result["features"]] = {
                "params": result["params"], "precision": result["precision"],
            }  # fmt: skip
    write_json(FROZEN, frozen)
    bonus = frozen["threshold"]["with_investigations"]["params"]["bonus"]
    curve = {
        name: {
            str(size): measure(monthly_alerts(rows, score, size), recalled)["precision"]
            for size in (10, 25, 50, 100, 200)
        }
        for name, score in (
            ("without_investigations", METHODS["threshold"](FEATURES).score(rows)),
            ("with_investigations", METHODS["threshold"](FEATURES, bonus=bonus).score(rows)),
        )
    }
    write_json(RESULTS / "baseline_curve.json", curve)


def final() -> None:
    """The one run on 2024 to 2025."""
    if os.environ.get("FINAL") != "1":
        raise SystemExit("The test years run once. Set FINAL=1 to do it.")
    if FINAL_LOG.exists():
        raise SystemExit("The test years were already scored. A second run needs the owner's yes.")
    frozen = json.loads(FROZEN.read_text())
    with FINAL_LOG.open("a") as log:
        entry = {"started_at": datetime.now(UTC).isoformat(timespec="seconds"), "frozen": frozen}
        log.write(json.dumps(entry) + "\n")
    train, weight = training_sample(read_split("train"))
    label = train["recall_next_6m"].to_numpy()
    rows = read_split("test")
    recalled = recalled_pairs(rows)
    lists: dict[str, pd.DataFrame] = {}
    for method, choices in frozen.items():
        for name, choice in choices.items():
            model = METHODS[method](FEATURE_SETS[name], **choice["params"])
            score = model.fit(train, label, weight).score(rows)
            lists[f"{method}/{name}"] = monthly_alerts(rows, score)
            print("scored", method, name, flush=True)
    table = {key: measure(alerts, recalled) for key, alerts in lists.items()}
    for name in FEATURE_SETS:
        chosen = {k: v for k, v in lists.items() if k.endswith("/" + name)}
        intervals = bootstrap(chosen, recalled, f"threshold/{name}")
        for key, value in intervals.items():
            table[key]["intervals_95"] = value
    everything = pd.concat([a.assign(list=key) for key, a in lists.items()], ignore_index=True)
    everything.to_parquet("data/test_alerts.parquet")
    recalled.to_parquet("data/test_recalled.parquet")
    summary = {
        "rows": len(rows),
        "months": int(rows["as_of"].nunique()),
        "alerts_per_month": ALERTS_PER_MONTH,
        "horizon_months": HORIZON,
        "base_rate": float(rows["recall_next_6m"].mean()),
        "bootstrap_draws": BOOTSTRAPS,
        "methods": table,
    }
    write_json(RESULTS / "test.json", summary)
    print(json.dumps(summary, indent=1))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["tune", "final"])
    {"tune": tune, "final": final}[parser.parse_args().step]()


if __name__ == "__main__":
    main()
