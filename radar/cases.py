"""After the test run: what the alerts were about, and three cases. Reads saved alerts only."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from radar.evaluate import BOOTSTRAPS, RESULTS, write_json
from radar.load import connect, one
from radar.models import SEED
from radar.panel import month_start

BEST = "logistic/with_investigations"
# Chosen by hand from the saved alerts: one early call, one that took two tries, one miss.
CASES = [
    ("early", "CHEVROLET|SILVERADO 1500|2021", "engine"),
    ("second_try", "RAM|2500|2018", "service_brakes"),
    ("miss", "BMW|X3|2013", "engine"),
]
ID = "make || '|' || model || '|' || model_year"
WORDS = {"service_brakes": "brakes"}


def read_alerts() -> pd.DataFrame:
    vehicles = pd.read_parquet("data/vehicles.parquet")["vehicle_id"].to_numpy()
    groups = np.array(json.loads(Path("data/components.json").read_text()), dtype=object)
    alerts = pd.read_parquet("data/test_alerts.parquet")
    return alerts.assign(vehicle=vehicles[alerts["vehicle"]], component=groups[alerts["component"]])


def campaigns(alerts: pd.DataFrame, connection: Any) -> dict[str, Any]:
    """One recall often covers many vehicles, so also count recalls, not only vehicles."""
    recalls = connection.execute(
        f"SELECT {ID} AS vehicle, component_group AS component, campaign_no, "
        "reported_on::TIMESTAMP AS recall_on FROM recall WHERE reported_on >= '2024-02-01'"
    ).df()
    recalled = pd.read_parquet("data/test_recalled.parquet")
    vehicles = pd.read_parquet("data/vehicles.parquet")["vehicle_id"].to_numpy()
    groups = np.array(json.loads(Path("data/components.json").read_text()), dtype=object)
    reachable = recalled.assign(
        vehicle=vehicles[recalled["vehicle"]], component=groups[recalled["component"]]
    )
    keys = ["vehicle", "component", "recall_on"]
    recalls["recall_on"] = recalls["recall_on"].astype(reachable["recall_on"].dtype)
    in_reach = reachable.merge(recalls, on=keys)["campaign_no"].nunique()
    rng = np.random.default_rng(SEED)
    methods = {}
    for name, rows in alerts.groupby("list"):
        found = rows[rows["recall_next_6m"] == 1].merge(recalls, on=keys)["campaign_no"]
        counts = found.value_counts()
        cluster = rows["vehicle"].str.split("|").str[0] + "|" + rows["component"]
        code = pd.factorize(cluster)[0]
        size, hits = np.bincount(code), np.bincount(code, rows["recall_next_6m"])
        picks = rng.integers(0, len(size), (BOOTSTRAPS, len(size)))
        shares = hits[picks].sum(axis=1) / size[picks].sum(axis=1)
        methods[name] = {
            "recalls_caught": int(counts.size),
            "largest_recall": str(counts.index[0]),
            "largest_recall_alerts": int(counts.iloc[0]),
            "precision_95_by_make_and_component": [
                float(q) for q in np.percentile(shares, [2.5, 97.5])
            ],
        }
    total = one(
        connection,
        "SELECT count(DISTINCT campaign_no) FROM recall "
        "WHERE reported_on >= '2024-02-01' AND reported_on < '2026-07-01'",
    )[0]
    return {"recalls_in_window": total, "recalls_in_reach": in_reach, "methods": methods}


def case(kind: str, vehicle: str, component: str, alerts: pd.DataFrame, connection: Any) -> dict:
    where = f"{ID} = ? AND component_group = ?"
    key = [vehicle, component]
    recall_on, campaign = one(
        connection,
        f"SELECT reported_on, campaign_no FROM recall WHERE {where} ORDER BY reported_on LIMIT 1",
        key,
    )
    monthly = connection.execute(
        "SELECT date_trunc('month', added)::DATE AS month, count(*) AS n FROM ("
        f"SELECT odi_no, min(date_added) AS added FROM complaint WHERE {where} GROUP BY odi_no) "
        "WHERE added < ? GROUP BY month ORDER BY month",
        [*key, recall_on],
    ).fetchall()
    counts = {m: n for m, n in monthly}
    first = date(recall_on.year - 2, recall_on.month, 1)
    index = range(first.year * 12 + first.month - 1, recall_on.year * 12 + recall_on.month)
    opened = connection.execute(
        f"SELECT action_no, opened_on FROM investigation WHERE {where} AND opened_on < ? "
        "ORDER BY opened_on",
        [*key, recall_on],
    ).fetchall()
    mine = alerts[(alerts["vehicle"] == vehicle) & (alerts["component"] == component)]
    listed = sorted(
        {(month_start(m), name) for m, name in zip(mine["as_of"], mine["list"], strict=True)}
    )
    return {
        "kind": kind,
        "vehicle": vehicle.replace("|", " "),
        "component": WORDS.get(component, component),
        "recall": campaign,
        "recall_on": recall_on.isoformat(),
        "complaints_before_recall": sum(counts.values()),
        "monthly": [[month_start(i).isoformat(), counts.get(month_start(i), 0)] for i in index],
        "investigations": [[a, d.isoformat()] for a, d in opened],
        "alerts": [[d.isoformat(), name] for d, name in listed],
    }  # fmt: skip


def main() -> None:
    connection = connect()
    alerts = read_alerts()
    write_json(RESULTS / "campaigns.json", campaigns(alerts, connection))
    cases = [case(*c, alerts, connection) for c in CASES]
    write_json(RESULTS / "cases.json", cases)
    for c in cases:
        print({k: v for k, v in c.items() if k != "monthly"}, [n for _, n in c["monthly"]])


if __name__ == "__main__":
    main()
