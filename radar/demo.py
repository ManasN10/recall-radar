"""Print the monthly list for one past month, from the sample data."""

from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path

from radar.models import Threshold
from radar.panel import FEATURES, build, read_tables
from radar.sample import sample_warehouse

MONTH = date(2010, 2, 1)
TOP = 10


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        tables = read_tables(sample_warehouse(Path(folder) / "sample.duckdb"))
    history, rows = next(build(tables, MONTH, MONTH))
    rows = rows.assign(score=Threshold(FEATURES).score(rows))
    top = rows.sort_values(["score", "n_new"], ascending=False).head(TOP)
    print(f"Unusual rises in complaints, as of {MONTH:%B %-d, %Y} (sample of 2,000 complaints)\n")
    print(f"{'Vehicle':<28}{'Component':<18}{'New':>4}{'Score':>8}  Recall within 6 months")
    for row in top.to_dict("records"):
        vehicle = str(history.vehicles[row["vehicle"]]).replace("|", " ")
        came = f"yes, {row['recall_on']:%Y-%m-%d}" if row["recall_next_6m"] else "no"
        print(
            f"{vehicle:<28}{history.groups[row['component']]:<18}{row['n_new']:>4.0f}"
            f"{row['score']:>8.2f}  {came}"
        )


if __name__ == "__main__":
    main()
