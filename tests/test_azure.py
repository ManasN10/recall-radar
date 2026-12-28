import os
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from radar import azure_sql
from radar.layouts import COMPLAINTS, INVESTIGATIONS, RECALLS, LayoutError
from radar.sample import FIXTURES

ROOT = Path(__file__).parent.parent


def test_each_table_has_its_own_merge():
    for table in ("complaint", "recall", "investigation"):
        assert f"MERGE {table} WITH" in azure_sql.merge_statement(table)


def test_later_loads_recheck_only_recent_complaints():
    frame = pd.DataFrame({"date_added": [date(2024, 1, 1), date(2024, 6, 1)], "cmplid": [1, 2]})
    assert len(azure_sql.recent(frame, None)) == 2
    assert azure_sql.recent(frame, date(2024, 6, 30))["cmplid"].tolist() == [2]


@pytest.fixture
def database():
    text = os.environ.get("TEST_SQL_SERVER")
    if not text:
        pytest.skip("set TEST_SQL_SERVER to an ODBC string for an empty SQL Server database")
    connection = azure_sql.connect(text, wait=60)
    azure_sql.create_tables(connection)
    cursor = connection.cursor()
    for table in ("complaint", "recall", "investigation", "load_run"):
        cursor.execute(f"DELETE FROM {table}")
    connection.commit()
    yield connection
    connection.close()


def test_sql_server_load_is_safe_to_repeat(database):
    for name, layout in (
        ("complaints.txt", COMPLAINTS),
        ("recalls.txt", RECALLS),
        ("investigations.txt", INVESTIGATIONS),
    ):
        first = azure_sql.load_file(database, FIXTURES / name, layout)
        second = azure_sql.load_file(database, FIXTURES / name, layout)
        assert first["new"] == first["rows"] > 20 and first["changed"] == 0
        assert (second["new"], second["changed"]) == (0, 0)
    cursor = database.cursor()
    cursor.execute("UPDATE recall SET reported_on = '1999-01-01'")
    database.commit()
    again = azure_sql.load_file(database, FIXTURES / "recalls.txt", RECALLS)
    assert again["new"] == 0 and again["changed"] == again["rows"]


def test_changed_layout_writes_nothing(database, tmp_path):
    bad = tmp_path / "bad.txt"
    bad.write_bytes(b"one\ttwo\n" * 10)
    with pytest.raises(LayoutError):
        azure_sql.load_file(database, bad, COMPLAINTS)
    assert database.cursor().execute("SELECT COUNT(*) FROM load_run").fetchone()[0] == 0
