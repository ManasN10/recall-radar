"""Rebuild random past months from files cut at that date, and compare with the panel (AC1)."""

from __future__ import annotations

import json
import multiprocessing
import random
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from radar.load import connect
from radar.panel import (
    FEATURES,
    PANEL_END,
    PANEL_START,
    Tables,
    build,
    month_index,
    month_start,
    read_tables,
)


def rebuild(tables: Tables, as_of: int) -> pd.DataFrame:
    """The month's rows, built from tables that hold nothing dated on or after it."""
    day = month_start(as_of)
    history, frame = next(build(tables.cut(day), day, day))
    return with_names(frame, history.vehicles, history.groups)


def with_names(frame: pd.DataFrame, vehicles: np.ndarray, groups: list[str]) -> pd.DataFrame:
    named = frame.assign(
        vehicle=np.asarray(vehicles, dtype=object)[frame["vehicle"]],
        component=np.asarray(groups, dtype=object)[frame["component"]],
    )
    return named.sort_values(["vehicle", "component"]).reset_index(drop=True)


def differences(full: pd.DataFrame, past: pd.DataFrame) -> int:
    """Rows that are missing on either side, plus feature values that are not identical."""
    keys = ["vehicle", "component"]
    if len(full) != len(past) or not full[keys].equals(past[keys]):
        both = full[keys].merge(past[keys], how="outer", indicator=True)
        return int((both["_merge"] != "both").sum())
    return int((full[FEATURES].to_numpy() != past[FEATURES].to_numpy()).sum())


_shared: dict[str, Any] = {}  # read once, then inherited by the worker processes


def check_month(as_of: int) -> dict[str, Any]:
    full = pd.read_parquet("data/panel.parquet", filters=[("as_of", "==", as_of)])
    full = with_names(full, _shared["vehicles"], _shared["groups"])
    return {
        "as_of": month_start(as_of).isoformat(),
        "rows": len(full),
        "differences": differences(full, rebuild(_shared["tables"], as_of)),
    }


def main(months: int = 24, seed: int = 7) -> None:
    connection = connect()
    tables = read_tables(connection)
    connection.close()
    _shared.update(
        tables=tables,
        vehicles=pd.read_parquet("data/vehicles.parquet")["vehicle_id"].to_numpy(),
        groups=json.loads(Path("data/components.json").read_text()),
    )
    choices = range(month_index(PANEL_START), month_index(PANEL_END) + 1)
    picked = sorted(random.Random(seed).sample(choices, months))
    report = []
    with ProcessPoolExecutor(3, mp_context=multiprocessing.get_context("fork")) as pool:
        for entry in pool.map(check_month, picked):
            report.append(entry)
            print(json.dumps(entry), flush=True)
    result = {"months": months, "seed": seed, "checks": report,
              "passed": all(r["differences"] == 0 and r["rows"] > 0 for r in report)}  # fmt: skip
    Path("results/leakage.json").write_text(json.dumps(result, indent=2) + "\n")
    print("passed" if result["passed"] else "FAILED")
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
