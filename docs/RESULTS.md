# Results

All runs: December 28, 2026, on NHTSA files dated December 27, 2026.
The test run is commit `47cc9d0`; its frozen settings are in `04ce8e6`. Evidence files are written by
the command shown.

| ID | Status | Evidence |
|---|---|---|
| M0 gate | Go. 1,215 recalls had 10 or more earlier complaints; 300 were needed | `make load`, `results/gate.json` |
| AC1 | Passed. 24 random months rebuilt from files cut at that date, 0 differences | `make leakage`, `results/leakage.json` |
| AC2 | Passed. Precision, recall and median warning are published for 2024 to 2025. Scored once | `make evaluate FINAL=1`, `results/test.json`, `results/final_runs.jsonl` |
| AC3 | Passed. Three methods, same rows, 95% intervals | `results/test.json` |
| AC4 | Passed. Every method with and without open investigations | `results/test.json` |
| AC5 | Passed. Three cases, one a miss | `docs/cases.md`, `results/cases.json` |
| AC6 | Not started. 0 of 14 days. Needs an Azure subscription | |
| AC7 | Every text maps to one group and 0% is unknown to the map. But 5.5% of complaint rows are ones NHTSA itself files as "unknown or other". Counting those, the 2% limit is missed. The owner reviewed the map on December 28, 2026 | `results/map_coverage.json` |

The database load was also run against SQL Server 2022 in a container, twice with the same files:
the second run added and changed nothing (`tests/test_azure.py`).

Validation results for every setting tried are in `results/validation.json`. The settings used on the
test years are in `results/frozen.json`, committed before the test run.
