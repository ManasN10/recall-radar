"""Parse the flat files and merge them into the warehouse (DuckDB locally)."""

from __future__ import annotations

import json
import os
import uuid
from collections.abc import Iterable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from radar.components import OTHER, UNSPECIFIED, read_map
from radar.download import latest, raw_root, sha256
from radar.layouts import (
    COMPLAINTS,
    INVESTIGATIONS,
    RECALLS,
    SOURCES,
    Layout,
    ParseStats,
    check,
    open_lines,
    parse_date,
    parse_int,
    parse_lines,
)

SCHEMA = Path(__file__).parent.parent / "sql" / "schema.sql"
TABLE_COLUMNS = {
    "complaint": [
        "cmplid", "odi_no", "make", "model", "model_year", "component_raw", "component_group",
        "date_added", "date_failed", "crash", "fire", "injured", "deaths", "first_seen_file",
    ],
    "recall": ["campaign_no", "make", "model", "model_year", "component_group", "reported_on"],
    "investigation": [
        "action_no", "make", "model", "model_year", "component_group", "opened_on", "closed_on",
    ],
}  # fmt: skip
KEYS = {
    "complaint": ["cmplid"],
    "recall": ["campaign_no", "make", "model", "model_year", "component_group"],
    "investigation": ["action_no", "make", "model", "model_year", "component_group"],
}
TABLE_OF = {
    COMPLAINTS.name: "complaint",
    RECALLS.name: "recall",
    INVESTIGATIONS.name: "investigation",
}


def warehouse_path() -> Path:
    return Path(os.environ.get("WAREHOUSE") or "data/radar.duckdb")


def clean_rows(
    rows: Iterable[dict[str, str]], layout: Layout, groups: dict[str, str], file_name: str
) -> Iterator[tuple[Any, ...]]:
    """Typed rows for one table. Vehicles with a known model year only."""
    for row in rows:
        if row.get("product_type", "V") != "V":
            continue
        year = parse_int(row["model_year"])
        if not 1900 < year < 9999:
            continue
        make, model = row["make"].upper(), row["model"].upper()
        raw = row["component_raw"]
        group = groups.get(raw, OTHER)
        if layout is COMPLAINTS:
            added = parse_date(row["date_added"])
            if added is None:
                continue
            yield (
                int(row["cmplid"]), int(row["odi_no"]), make, model, year, raw, group,
                added, parse_date(row["date_failed"]), int(row["crash"] == "Y"),
                int(row["fire"] == "Y"), parse_int(row["injured"]), parse_int(row["deaths"]),
                file_name,
            )  # fmt: skip
        elif layout is RECALLS:
            reported = parse_date(row["reported_on"])
            if reported is not None:
                yield (row["campaign_no"], make, model, year, group, reported)
        else:
            opened = parse_date(row["opened_on"])
            if opened is not None:
                closed = parse_date(row["closed_on"])
                yield (row["action_no"], make, model, year, group, opened, closed)


def read_table(path: Path, layout: Layout, groups: dict[str, str]) -> pd.DataFrame:
    """One flat file as a table, with one row per key. Raises before anything is written."""
    stats = ParseStats()
    rows = clean_rows(parse_lines(open_lines(path), layout, stats), layout, groups, path.name)
    table = TABLE_OF[layout.name]
    frame = pd.DataFrame.from_records(list(rows), columns=TABLE_COLUMNS[table])
    check(stats, layout)
    if table == "recall":
        frame = frame.sort_values("reported_on")
    elif table == "investigation":
        frame = frame.sort_values(["opened_on", "closed_on"], na_position="last")
    return frame.drop_duplicates(KEYS[table], keep="first").reset_index(drop=True)


def one(connection: duckdb.DuckDBPyConnection, sql: str, params: list[Any] | None = None) -> Any:
    """The only row of a query. fetchall, because an unread result blocks the connection."""
    return connection.execute(sql, params or []).fetchall()[0]


def connect(path: Path | None = None) -> duckdb.DuckDBPyConnection:
    path = path or warehouse_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(str(path))
    if not one(connection, "SELECT count(*) FROM duckdb_tables() WHERE table_name = 'load_run'")[0]:
        connection.execute(SCHEMA.read_text())
    return connection


def merge(connection: duckdb.DuckDBPyConnection, table: str, frame: pd.DataFrame) -> dict[str, int]:
    """Add new keys and update changed rows, in one transaction."""
    keys = KEYS[table]
    values = [c for c in TABLE_COLUMNS[table] if c not in keys and c != "first_seen_file"]
    same_key = " AND ".join(f"t.{k} = s.{k}" for k in keys)
    differs = " OR ".join(f"t.{v} IS DISTINCT FROM s.{v}" for v in values)
    columns = ", ".join(TABLE_COLUMNS[table])
    connection.register("incoming_frame", frame)
    connection.execute("BEGIN")
    try:
        connection.execute(
            f"CREATE TEMP TABLE incoming AS SELECT * FROM {table} LIMIT 0;"
            f"INSERT INTO incoming ({columns}) SELECT {columns} FROM incoming_frame"
        )
        changed = one(
            connection,
            f"UPDATE {table} AS t SET {', '.join(f'{v} = s.{v}' for v in values)} "
            f"FROM incoming s WHERE {same_key} AND ({differs})",
        )[0]
        new = one(
            connection,
            f"INSERT INTO {table} ({columns}) SELECT {columns} FROM incoming s "
            f"WHERE NOT EXISTS (SELECT 1 FROM {table} t WHERE {same_key})",
        )[0]
        connection.execute("DROP TABLE incoming; COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise
    finally:
        connection.unregister("incoming_frame")
    return {"new": int(new), "changed": int(changed)}


def load_file(connection: duckdb.DuckDBPyConnection, path: Path, layout: Layout) -> dict[str, Any]:
    started = datetime.now(UTC).replace(tzinfo=None)
    frame = read_table(path, layout, read_map())
    counts = merge(connection, TABLE_OF[layout.name], frame)
    run = (
        uuid.uuid4().hex, path.name, sha256(path), len(frame), counts["new"], counts["changed"],
        started, datetime.now(UTC).replace(tzinfo=None),
    )  # fmt: skip
    connection.execute("INSERT INTO load_run VALUES (?,?,?,?,?,?,?,?)", run)
    return {"file": path.name, "rows": len(frame), **counts}


def map_coverage(connection: duckdb.DuckDBPyConnection) -> dict[str, float | int]:
    total, other, unspecified = one(
        connection,
        "SELECT count(*), count(*) FILTER (component_group = ?), "
        "count(*) FILTER (component_group = ?) FROM complaint",
        [OTHER, UNSPECIFIED],
    )
    return {
        "complaint_rows": total,
        "other_share": other / total,
        "unspecified_share": unspecified / total,
    }


def main() -> None:
    connection = connect()
    for source, layout in SOURCES.items():
        path = latest(Path(source).name, raw_root())
        if path is None:
            raise SystemExit(f"{source} is missing: run `make load`, which downloads it first")
        print(json.dumps(load_file(connection, path, layout)), flush=True)
    Path("results").mkdir(exist_ok=True)
    report = map_coverage(connection)
    Path("results/map_coverage.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
