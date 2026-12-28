"""The warehouse in Azure SQL Database: same tables and same parser as the local one."""

from __future__ import annotations

import os
import re
import time
import uuid
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from radar.components import read_map
from radar.download import sha256
from radar.layouts import Layout
from radar.load import SCHEMA, TABLE_COLUMNS, TABLE_OF, read_table

MERGE = SCHEMA.with_name("merge.sql")
CHUNK = 20_000
RECHECK_DAYS = 60  # after the first load, complaints added in this window are compared again
WAKE_SECONDS = 120  # a paused serverless database refuses connections while it starts


def connection_string() -> str:
    parts = [
        "Driver={ODBC Driver 18 for SQL Server}",
        f"Server=tcp:{os.environ['SQL_SERVER']},1433",
        f"Database={os.environ.get('SQL_DATABASE', 'radar')}",
        "Encrypt=yes",
        "Connection Timeout=30",
        "Authentication=ActiveDirectoryMsi",
        f"UID={os.environ['AZURE_CLIENT_ID']}",
    ]
    return ";".join(parts)


def connect(text: str | None = None, wait: float = WAKE_SECONDS) -> Any:
    import pyodbc

    deadline = time.monotonic() + wait
    while True:
        try:
            return pyodbc.connect(text or connection_string(), autocommit=False)
        except pyodbc.Error:
            if time.monotonic() >= deadline:
                raise
            time.sleep(10)


def create_tables(connection: Any) -> None:
    """Create the tables and their staging copies when they are missing."""
    cursor = connection.cursor()
    if cursor.execute("SELECT OBJECT_ID('load_run')").fetchone()[0] is None:
        for statement in SCHEMA.read_text().split(";"):
            if "CREATE TABLE" in statement:
                cursor.execute(statement)
    for table in TABLE_COLUMNS:
        cursor.execute(
            f"IF OBJECT_ID('{table}_stage') IS NULL SELECT TOP 0 * INTO {table}_stage FROM {table}"
        )
    connection.commit()


def merge_statement(table: str) -> str:
    sections = re.split(r"^-- table: (\w+)\n", MERGE.read_text(), flags=re.M)
    return dict(zip(sections[1::2], sections[2::2], strict=True))[table]


def recent(frame: pd.DataFrame, newest_loaded: date | None) -> pd.DataFrame:
    """Everything on the first load; after that, complaints added since shortly before the last."""
    if newest_loaded is None or "date_added" not in frame:
        return frame
    return frame[frame["date_added"] >= newest_loaded - timedelta(days=RECHECK_DAYS)]


def load_file(connection: Any, path: Path, layout: Layout) -> dict[str, Any]:
    started = datetime.now(UTC).replace(tzinfo=None)
    table = TABLE_OF[layout.name]
    columns = TABLE_COLUMNS[table]
    frame = read_table(path, layout, read_map())  # raises on a changed layout, before any write
    cursor = connection.cursor()
    newest = None
    if table == "complaint":
        newest = cursor.execute("SELECT MAX(date_added) FROM complaint").fetchone()[0]
    frame = recent(frame, newest)
    cursor.execute(f"TRUNCATE TABLE {table}_stage")
    connection.commit()
    cursor.fast_executemany = True
    insert = (
        f"INSERT INTO {table}_stage ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})"
    )
    for start in range(0, len(frame), CHUNK):
        part = frame.iloc[start : start + CHUNK][columns].astype(object)
        cursor.executemany(insert, part.where(part.notna(), None).to_numpy().tolist())
        connection.commit()
    added, changed = cursor.execute(merge_statement(table)).fetchone()
    cursor.execute(
        "INSERT INTO load_run VALUES (?,?,?,?,?,?,?,?)",
        (uuid.uuid4().hex, path.name, sha256(path), len(frame), added, changed, started,
         datetime.now(UTC).replace(tzinfo=None)),
    )  # fmt: skip
    connection.commit()
    return {"file": path.name, "rows": len(frame), "new": added, "changed": changed}
