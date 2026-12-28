# Decisions

What was chosen, why, and how to undo it. All were made before the test years were scored, unless
marked otherwise.

| Choice | Why | To undo |
|---|---|---|
| A row is scored on the first day of a month and uses only records dated before it. The recall month itself is never a scored month's past | One clear cut-off date. Scoring on the first of the month cannot mix before and after the recall | `History.before` in `radar/panel.py` |
| A vehicle and component series starts at that pair's first complaint | Before it there is nothing to rank. Recalls of pairs with no complaint are counted separately as out of reach | `History.in_panel` |
| The monthly list is filled to 50 after passing over repeats | "Top 50" then stays the same size for every method, so precision is comparable | `monthly_alerts` in `radar/evaluate.py` |
| NHTSA's "unknown or other" text goes to `unspecified`, not `other`. It counts toward a vehicle's total but gets no alerts | An alert about an unknown part is no use. `other` is kept for text the map doesn't know | `data_ref/component_map.csv` |
| Hybrid propulsion counts as electrical; "fuel/propulsion system" as fuel | Closest match to what those complaints are filed under | The map |
| Launch date is taken as September before the model year | Real sale dates aren't in the files | `months_since_launch` |
| Peer figures come from the 12 months before the scored one; with fewer than 30 peer rows, all ages are used | Few vehicles share an exact cell | `Peers` |
| Models train on every row before a recall and 1 in 5 of the rest, weighted back up | 14 million mostly empty rows slow tuning without changing the ranking much | `NEGATIVE_SHARE` |
| The component group is a model input | It is part of the row's key and known in advance | `radar/models.py` |
| In Azure, later loads recheck complaints added since 60 days before the newest one | Sending 2.2 million rows daily would use up the free database allowance. An edit to an older complaint is missed there until a full reload | `RECHECK_DAYS` |
| The function's managed identity is the SQL administrator | No password and no manual SQL step. The database serves only this project | `infra/main.bicep` |
| Raw files in blob storage are deleted after 7 days | Each day's complaints file is 380 MB | The lifecycle rule in `infra/main.bicep` |
