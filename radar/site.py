"""Write site/data.js from the result files, so the page never holds a hand-typed number."""

from __future__ import annotations

import json
from pathlib import Path

from radar.cases import read_alerts
from radar.evaluate import RESULTS
from radar.panel import month_start

OUT = Path("site/data.js")


def main() -> None:
    alerts = read_alerts()
    lists: dict[str, dict[str, list[list[object]]]] = {}
    for row in alerts.sort_values(["list", "as_of", "rank"]).to_dict("records"):
        month = month_start(row["as_of"]).isoformat()
        came = f"{row['recall_on']:%Y-%m-%d}" if row["recall_next_6m"] else None
        lists.setdefault(row["list"], {}).setdefault(month, []).append(
            [row["vehicle"].replace("|", " "), row["component"], int(row["n_new"]), came]
        )
    data = {
        name: json.loads((RESULTS / f"{name}.json").read_text())
        for name in ("test", "frozen", "campaigns", "cases", "gate", "panel")
    }
    text = json.dumps({**data, "alerts": lists}, separators=(",", ":"))
    OUT.write_text(f"window.RADAR = {text};\n")
    print(f"{OUT}: {OUT.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
