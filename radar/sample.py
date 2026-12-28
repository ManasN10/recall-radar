"""The committed sample: 2,000 real complaint rows without text, and their recalls."""

from __future__ import annotations

from pathlib import Path

import duckdb

from radar.components import read_map
from radar.layouts import COMPLAINTS, INVESTIGATIONS, RECALLS
from radar.load import TABLE_OF, connect, merge, read_table

FIXTURES = Path(__file__).parent.parent / "tests" / "fixtures"
FILES = {
    "complaints.txt": COMPLAINTS,
    "recalls.txt": RECALLS,
    "investigations.txt": INVESTIGATIONS,
}


def sample_warehouse(path: Path) -> duckdb.DuckDBPyConnection:
    connection = connect(path)
    for name, layout in FILES.items():
        merge(connection, TABLE_OF[layout.name], read_table(FIXTURES / name, layout, read_map()))
    return connection
