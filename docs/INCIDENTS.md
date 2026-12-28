# Incidents

| What happened | Cause and fix | What catches it now |
|---|---|---|
| The second load of the same files crashed | DuckDB 2.0 blocks a connection while a result is unread, and `connect` left one unread. All single-row reads now go through `one` | `test_reopened_warehouse_loads_again` |
| Gradient boosting failed to start | The row weights went into LightGBM's third argument, which is a reference dataset. They are now passed by name | `test_models_rank_a_planted_signal` |
| The recalls file wasn't at its old address | NHTSA now splits recalls into two files, before and after 2010. Both are loaded | `make load` fails on a missing file |
| The planned intervals were too narrow | Resampling single vehicles treats 32 alerts from one recall as 32 separate successes. A second interval, by make and part, was added after the test run and is shown beside the planned one | `results/campaigns.json` |
| The results page was blank in its first version | A script variable was named `top`, which browsers reserve | Found by opening the page. There is no automatic test for it |
