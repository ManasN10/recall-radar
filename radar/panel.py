"""Monthly panel: one row per vehicle, component group and as-of date.

Every row is scored on the first day of a month, its `as_of` date, using only records dated before
it. `History` holds one column per calendar month, and a feature function is only ever given the
columns before `as_of`, so later data is out of reach rather than merely avoided.
"""

from __future__ import annotations

import argparse
import json
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from radar.components import OTHER, UNSPECIFIED
from radar.labels import NO_RECALL, label_at
from radar.load import connect, one

FIRST_MONTH = 1995 * 12  # NHTSA's complaint file starts in January 1995
PANEL_START, PANEL_END = date(2010, 2, 1), date(2026, 1, 1)
PEER_MONTHS = 12
MIN_PEER_ROWS = 30
MAX_AGE = 40
BAND_EDGES = np.array([10, 50, 200, 1000])  # total complaints about the vehicle so far
PANEL_PATH = Path("data/panel.parquet")
VEHICLES_PATH = Path("data/vehicles.parquet")
FEATURES = [
    "n_new", "n_prev_3", "n_prev_12", "z_vs_peers", "crash_share", "fire_share",
    "months_since_launch", "total_complaints_vehicle", "open_investigation",
]  # fmt: skip


def month_index(day: date) -> int:
    return day.year * 12 + day.month - 1


def month_start(index: int) -> date:
    return date(index // 12, index % 12 + 1, 1)


@dataclass
class Tables:
    complaint: pd.DataFrame
    recall: pd.DataFrame
    investigation: pd.DataFrame

    def cut(self, as_of: date) -> Tables:
        """What the files would have held just before `as_of`."""
        day = pd.Timestamp(as_of)
        seen = self.investigation[self.investigation["opened_on"] < day].copy()
        seen.loc[seen["closed_on"] >= day, "closed_on"] = pd.NaT
        return Tables(
            self.complaint[self.complaint["date_added"] < day],
            self.recall[self.recall["reported_on"] < day],
            seen,
        )


def read_tables(connection: duckdb.DuckDBPyConnection) -> Tables:
    vehicle = "make || '|' || model || '|' || model_year AS vehicle_id, model_year"
    frames = [
        connection.execute(
            f"SELECT {vehicle}, component_group, odi_no, date_added, crash, fire FROM complaint"
        ).df(),
        connection.execute(f"SELECT {vehicle}, component_group, reported_on FROM recall").df(),
        connection.execute(
            f"SELECT {vehicle}, component_group, opened_on, closed_on FROM investigation"
        ).df(),
    ]
    for frame in frames:
        for column in frame.columns.intersection(
            ["date_added", "reported_on", "opened_on", "closed_on"]
        ):
            frame[column] = frame[column].astype("datetime64[s]")
    return Tables(*frames)


def _months(days: pd.Series) -> np.ndarray:
    return (days.dt.year * 12 + days.dt.month - 1).to_numpy(np.int64)


def _codes(values: pd.Series, known: np.ndarray | list[str]) -> np.ndarray:
    """Position of each value in `known`, or -1."""
    return (
        pd.Index(known, dtype=object).get_indexer(pd.Index(values, dtype=object)).astype(np.int64)
    )


def _count_matrix(rows: np.ndarray, columns: np.ndarray, shape: tuple[int, int]) -> np.ndarray:
    flat = np.bincount(rows * shape[1] + columns, minlength=shape[0] * shape[1])
    return flat.reshape(shape).astype(np.uint16)


@dataclass
class Before:
    """What was known just before one as-of month. Matrices have no later columns."""

    new: np.ndarray  # pair x month, complaints added that month
    crash: np.ndarray
    fire: np.ndarray
    vehicle_total: np.ndarray  # per pair, complaints about the whole vehicle so far
    model_year: np.ndarray
    open_investigation: np.ndarray
    as_of: int


class History:
    """All complaints collapsed to one count per complaint, vehicle, group and month."""

    def __init__(self, tables: Tables, last_as_of: date) -> None:
        self.n_months = month_index(last_as_of) - FIRST_MONTH
        complaints = tables.complaint[tables.complaint["date_added"] < pd.Timestamp(last_as_of)]
        complaints = complaints[complaints["date_added"] >= "1995-01-01"]
        self.vehicles = np.sort(complaints["vehicle_id"].unique().astype(object))
        self.groups = sorted(set(complaints["component_group"]) - {UNSPECIFIED, OTHER})
        vehicle = _codes(complaints["vehicle_id"], self.vehicles)
        month = _months(complaints["date_added"]) - FIRST_MONTH
        frame = pd.DataFrame(
            {
                "vehicle": vehicle,
                "group": _codes(complaints["component_group"], self.groups),
                "odi_no": complaints["odi_no"].to_numpy(),
                "month": month,
                "crash": complaints["crash"].to_numpy(),
                "fire": complaints["fire"].to_numpy(),
            }
        )
        # A complaint counts once per vehicle, in the first month any of its rows appeared.
        whole = frame.groupby(["vehicle", "odi_no"], sort=False)["month"].min().reset_index()
        shape = (len(self.vehicles), self.n_months)
        self._vehicle_cumulative = np.cumsum(
            _count_matrix(whole["vehicle"].to_numpy(), whole["month"].to_numpy(), shape),
            axis=1,
            dtype=np.int32,
        )
        # And once per component group, with the crash and fire marks it had that month.
        named = frame[frame["group"] >= 0]
        once = named.groupby(["vehicle", "group", "odi_no", "month"], as_index=False, sort=True)[
            ["crash", "fire"]
        ].max()
        once = once.drop_duplicates(["vehicle", "group", "odi_no"], keep="first")
        key = once["vehicle"].to_numpy() * len(self.groups) + once["group"].to_numpy()
        self._pair_keys, pair = np.unique(key, return_inverse=True)
        self.pair_vehicle = self._pair_keys // len(self.groups)
        self.pair_group = self._pair_keys % len(self.groups)
        years = [int(v.rsplit("|", 1)[1]) for v in self.vehicles]
        self.pair_model_year = np.array(years, dtype=np.int64)[self.pair_vehicle]
        shape = (len(self._pair_keys), self.n_months)
        months = once["month"].to_numpy()
        self._new = _count_matrix(pair, months, shape)
        crash, fire = once["crash"].to_numpy() == 1, once["fire"].to_numpy() == 1
        self._crash = _count_matrix(pair[crash], months[crash], shape)
        self._fire = _count_matrix(pair[fire], months[fire], shape)
        self.first_complaint = FIRST_MONTH + (self._new > 0).argmax(axis=1)
        self.first_recall = self._first_recall(tables.recall)
        self._investigations = self._link(tables.investigation)

    def _link(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Attach the pair number; rows about pairs without complaints are dropped."""
        vehicle = _codes(frame["vehicle_id"], self.vehicles)
        group = _codes(frame["component_group"], self.groups)
        key = np.where((vehicle < 0) | (group < 0), -1, vehicle * len(self.groups) + group)
        position = np.searchsorted(self._pair_keys, key).clip(max=len(self._pair_keys) - 1)
        found = self._pair_keys[position] == key
        return frame.assign(pair=position)[found]

    def _first_recall(self, recalls: pd.DataFrame) -> np.ndarray:
        first = self._link(recalls).groupby("pair")["reported_on"].min()
        months = np.full(len(self._pair_keys), NO_RECALL, dtype=np.int64)
        months[first.index.to_numpy()] = _months(first)
        self.first_recall_day = np.full(len(self._pair_keys), "NaT", dtype="datetime64[D]")
        self.first_recall_day[first.index.to_numpy()] = first.to_numpy().astype("datetime64[D]")
        return months

    def before(self, as_of: int) -> Before:
        stop = as_of - FIRST_MONTH
        if not 0 < stop <= self.n_months:
            raise ValueError(f"no history before {month_start(as_of)}")
        opened = self._investigations["opened_on"]
        closed = self._investigations["closed_on"]
        day = pd.Timestamp(month_start(as_of))
        is_open = (opened < day) & (closed.isna() | (closed >= day))
        flag = np.zeros(len(self._pair_keys), dtype=np.int64)
        flag[self._investigations.loc[is_open, "pair"].to_numpy()] = 1
        return Before(
            self._new[:, :stop],
            self._crash[:, :stop],
            self._fire[:, :stop],
            self._vehicle_cumulative[self.pair_vehicle, stop - 1],
            self.pair_model_year,
            flag,
            as_of,
        )

    def in_panel(self, as_of: int) -> np.ndarray:
        """From the pair's first complaint until its first recall."""
        return (self.first_complaint < as_of) & (self.first_recall >= as_of)


# Feature functions. Each reads one `Before` and nothing else.
def n_new(seen: Before) -> np.ndarray:
    return seen.new[:, -1].astype(np.float32)


def n_prev_3(seen: Before) -> np.ndarray:
    return seen.new[:, -4:-1].sum(axis=1).astype(np.float32)


def n_prev_12(seen: Before) -> np.ndarray:
    return seen.new[:, -13:-1].sum(axis=1).astype(np.float32)


def _share(part: np.ndarray, whole: np.ndarray) -> np.ndarray:
    total = whole.sum(axis=1, dtype=np.int64)
    return (part.sum(axis=1, dtype=np.int64) / np.maximum(total, 1)).astype(np.float32)


def crash_share(seen: Before) -> np.ndarray:
    return _share(seen.crash, seen.new)


def fire_share(seen: Before) -> np.ndarray:
    return _share(seen.fire, seen.new)


def months_since_launch(seen: Before) -> np.ndarray:
    """Launch is taken as September before the model year, since sales dates are not published."""
    return (seen.as_of - ((seen.model_year - 1) * 12 + 8)).astype(np.float32)


def total_complaints_vehicle(seen: Before) -> np.ndarray:
    return seen.vehicle_total.astype(np.float32)


def open_investigation(seen: Before) -> np.ndarray:
    return seen.open_investigation.astype(np.float32)


SIMPLE_FEATURES: dict[str, Callable[[Before], np.ndarray]] = {
    f.__name__: f
    for f in (
        n_new, n_prev_3, n_prev_12, crash_share, fire_share, months_since_launch,
        total_complaints_vehicle, open_investigation,
    )
}  # fmt: skip


class Peers:
    """How many new complaints similar vehicles had, from months before the one being scored.

    Peers share the component group and volume band, and are within one model year of age.
    """

    def __init__(self, history: History) -> None:
        self.history = history
        self.shape = (len(history.groups), MAX_AGE + 3, len(BAND_EDGES) + 1)
        self._cells: dict[int, np.ndarray] = {}

    def _place(self, seen: Before) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        age = (seen.as_of // 12 - seen.model_year + 1).clip(0, MAX_AGE) + 1
        return self.history.pair_group, age, np.digitize(seen.vehicle_total, BAND_EDGES)

    def _month(self, as_of: int) -> np.ndarray:
        """Rows, sum and sum of squares of n_new in each cell, for one month's panel rows."""
        if as_of not in self._cells:
            seen = self.history.before(as_of)
            rows = self.history.in_panel(as_of)
            cell = np.ravel_multi_index([p[rows] for p in self._place(seen)], self.shape)
            values = n_new(seen)[rows].astype(np.float64)
            size = int(np.prod(self.shape))
            self._cells[as_of] = np.stack(
                [np.bincount(cell, weights=values**k, minlength=size) for k in range(3)]
            ).reshape(3, *self.shape)
        return self._cells[as_of]

    def z_vs_peers(self, seen: Before) -> np.ndarray:
        total = np.sum([self._month(seen.as_of - k) for k in range(1, PEER_MONTHS + 1)], axis=0)
        near = total.copy()
        near[:, :, 1:-1] += total[:, :, :-2] + total[:, :, 2:]
        any_age = np.broadcast_to(total.sum(axis=2, keepdims=True), total.shape)
        near = np.where(near[0] >= MIN_PEER_ROWS, near, any_age)
        count = np.maximum(near[0], 1)
        mean = near[1] / count
        variance = np.maximum(near[2] / count - mean**2, 0)
        place = self._place(seen)
        return ((n_new(seen) - mean[place]) / np.sqrt(variance[place] + 1)).astype(np.float32)


def rows_at(history: History, peers: Peers, as_of: int) -> pd.DataFrame:
    seen = history.before(as_of)
    keep = history.in_panel(as_of)
    columns = {name: function(seen)[keep] for name, function in SIMPLE_FEATURES.items()}
    columns["z_vs_peers"] = peers.z_vs_peers(seen)[keep]
    return pd.DataFrame(
        {
            "as_of": np.full(int(keep.sum()), as_of, dtype=np.int32),
            "vehicle": history.pair_vehicle[keep].astype(np.int32),
            "component": history.pair_group[keep].astype(np.int8),
            **{name: columns[name] for name in FEATURES},
        }
    )


def build(tables: Tables, start: date, end: date) -> Iterator[tuple[History, pd.DataFrame]]:
    """Panel rows for each as-of month from start to end, both included."""
    history = History(tables, end)
    peers = Peers(history)
    for as_of in range(month_index(start), month_index(end) + 1):
        frame = rows_at(history, peers, as_of)
        keep = history.in_panel(as_of)
        frame["recall_next_6m"] = label_at(history.first_recall[keep], as_of)
        frame["recall_on"] = history.first_recall_day[keep]
        yield history, frame


def main() -> None:
    argparse.ArgumentParser(description=__doc__).parse_args()
    started = time.time()
    connection = connect()
    tables = read_tables(connection)
    last_day = one(connection, "SELECT max(date_added) FROM complaint")[0]
    connection.close()
    writer: pq.ParquetWriter | None = None
    rows = positives = 0
    history: History | None = None
    for current, frame in build(tables, PANEL_START, PANEL_END):
        history = current
        table = pa.Table.from_pandas(frame, preserve_index=False)
        writer = writer or pq.ParquetWriter(PANEL_PATH, table.schema)
        writer.write_table(table)
        rows += len(frame)
        positives += int(frame["recall_next_6m"].sum())
    assert writer is not None and history is not None
    writer.close()
    names = pd.DataFrame({"vehicle_id": history.vehicles.astype(str)})
    names.to_parquet(VEHICLES_PATH)
    Path("data/components.json").write_text(json.dumps(history.groups))
    report = {
        "rows": rows,
        "rows_before_a_recall": positives,
        "vehicles": len(history.vehicles),
        "vehicle_component_pairs": len(history.pair_group),
        "component_groups": len(history.groups),
        "first_as_of": PANEL_START.isoformat(),
        "last_as_of": PANEL_END.isoformat(),
        "complaints_through": last_day.isoformat(),
        "seconds": round(time.time() - started),
    }
    Path("results/panel.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
