import pandas as pd

from radar.components import read_map
from radar.layouts import COMPLAINTS
from radar.load import merge, one, read_table
from radar.sample import FIXTURES, sample_warehouse


def test_same_file_twice_adds_nothing(tmp_path):
    connection = sample_warehouse(tmp_path / "w.duckdb")
    before = one(connection, "SELECT count(*) FROM complaint")[0]
    frame = read_table(FIXTURES / "complaints.txt", COMPLAINTS, read_map())
    assert before == len(frame) > 1900
    assert merge(connection, "complaint", frame) == {"new": 0, "changed": 0}
    assert one(connection, "SELECT count(*) FROM complaint")[0] == before


def test_changed_row_is_updated_but_keeps_its_first_file(tmp_path):
    connection = sample_warehouse(tmp_path / "w.duckdb")
    frame = read_table(FIXTURES / "complaints.txt", COMPLAINTS, read_map()).head(1)
    changed = frame.assign(injured=9, first_seen_file="later.zip")
    assert merge(connection, "complaint", changed) == {"new": 0, "changed": 1}
    row = one(
        connection,
        "SELECT injured, first_seen_file FROM complaint WHERE cmplid = ?",
        [int(frame["cmplid"].iloc[0])],
    )
    assert row == (9, "complaints.txt")


def test_new_rows_are_added(tmp_path):
    connection = sample_warehouse(tmp_path / "w.duckdb")
    frame = read_table(FIXTURES / "complaints.txt", COMPLAINTS, read_map()).head(2)
    new = pd.concat([frame, frame.assign(cmplid=[1, 2])])
    assert merge(connection, "complaint", new) == {"new": 2, "changed": 0}


def test_reopened_warehouse_loads_again(tmp_path):
    sample_warehouse(tmp_path / "w.duckdb").close()
    connection = sample_warehouse(tmp_path / "w.duckdb")
    assert one(connection, "SELECT count(*) FROM complaint")[0] > 1900
