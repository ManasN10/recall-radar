"""M0: are there enough recalls with earlier complaints to learn from?"""

from __future__ import annotations

import json
from pathlib import Path

from radar.load import connect, one

QUERY = """
WITH c AS (SELECT make, model, model_year, component_group, odi_no, min(date_added) AS added
           FROM complaint WHERE component_group NOT IN ('unspecified', 'other') GROUP BY ALL),
r AS (SELECT * FROM recall WHERE reported_on BETWEEN '2010-01-01' AND '2025-12-31'),
m AS (SELECT r.campaign_no, r.make, r.model, r.model_year, r.component_group, count(*) AS n
      FROM r JOIN c USING (make, model, model_year, component_group)
      WHERE c.added < r.reported_on GROUP BY ALL)
SELECT (SELECT count(DISTINCT campaign_no) FROM r), count(DISTINCT campaign_no),
       count(DISTINCT campaign_no) FILTER (n >= 10), count(*) FILTER (n >= 10) FROM m
"""
KNOWN = """
SELECT count(DISTINCT c.odi_no) FROM complaint c JOIN recall r
USING (make, model, model_year, component_group)
WHERE r.campaign_no = '10V073000' AND c.model = 'COBALT' AND c.date_added < r.reported_on
"""


def main() -> None:
    connection = connect()
    recalls, with_any, with_ten, pairs = one(connection, QUERY)
    report = {
        "recalls_2010_2025": recalls,
        "with_an_earlier_complaint": with_any,
        "with_10_or_more": with_ten,
        "vehicle_component_pairs_with_10_or_more": pairs,
        "needed": 300,
        "go": with_ten >= 300,
        "known_recall": "10V073000, Chevrolet Cobalt power steering, March 2010",
        "known_recall_earlier_complaints": one(connection, KNOWN)[0],
    }
    Path("results/gate.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
