# Recall Radar: architecture

> How `SPEC.md` gets built. If the two disagree, `SPEC.md` wins.

Versions were checked on December 27, 2026. Pin exact versions in the lockfile during setup, and use the newest patch release of the version shown.

## 1. System at a glance

```mermaid
flowchart LR
  N[NHTSA flat files] --> F[Timer function] --> B[(Blob: raw by date)]
  F --> S[(Azure SQL)] --> P[panel builder] --> M[models] --> E[evaluation] --> W[results page]
```
Locally, DuckDB replaces Azure SQL. The panel is built in Python from Parquet either way.

## 2. Tech stack

| Tool | Version | Job, and why this one |
|---|---|---|
| Python | 3.13 | Pipeline and models |
| pandas | 3.1 | Panel building |
| scikit-learn, LightGBM | 1.10, 4.7 | Logistic regression and gradient boosting |
| DuckDB | 2.0 | Local warehouse and tests |
| Azure Functions | Python, timer trigger | Daily pull |
| Azure Blob Storage, Azure SQL Database | Free or lowest serverless tier | Raw files and tables |
| Bicep | Current | Azure infrastructure |

## 3. Folder tree

```text
recall-radar/
  radar/
    download.py  layouts.py  load.py
    components.py  panel.py  labels.py
    models.py  evaluate.py  cases.py
  data_ref/component_map.csv     # raw text, group, reviewed
  functions/daily_pull/          # calls radar.download and radar.load
  sql/schema.sql  merge.sql
  infra/main.bicep
  site/
  tests/fixtures/                # 2,000 real complaint rows without text
```

Every repo also has `README.md`, `SPEC.md`, `ARCHITECTURE.md`, `Makefile`, `.env.example`, `.github/workflows/ci.yml`, and `docs/` with `PLAN.md`, `DECISIONS.md`, `INCIDENTS.md` and `RESULTS.md`.

## 4. Data and external services

| Source or service | Access | Limits and traps |
|---|---|---|
| NHTSA complaints file | Public zip, tab-delimited, updated daily. No key | No header row; the layout file defines fields. One complaint repeats per component. Text can contain stray quotes, so turn quoting off |
| NHTSA recalls files | Same | Two files, before and after 2010. One row per campaign, vehicle and component |
| NHTSA investigations file | Same | Open and close dates by vehicle and component |
| Azure for Students | Human sign-up with a university email | $100 for 12 months, renewable while enrolled full time. No card needed |

## 5. Schemas and interfaces

```sql
complaint(cmplid PK, odi_no, make, model, model_year, component_raw, component_group,
          date_added, date_failed, crash, fire, injured, deaths, first_seen_file)
recall(campaign_no, make, model, model_year, component_group, reported_on,
          PRIMARY KEY (campaign_no, make, model, model_year, component_group))
investigation(action_no, make, model, model_year, component_group, opened_on, closed_on)
load_run(run_id, file_name, sha256, rows_in, rows_new, started_at, finished_at)

panel(vehicle_id, component_group, month, n_new, n_prev_3, n_prev_12, z_vs_peers,
      crash_share, fire_share, months_since_launch, total_complaints_vehicle,
      open_investigation, recall_next_6m, as_of)
```
`vehicle_id` = make, model and model year.

## 6. Core logic

**Collapse.** Count distinct `odi_no` per vehicle, component group and month. One complaint naming two components counts once in each.

**Panel rows.** Start at a vehicle's first complaint, end at its first recall for that component group. Keep months with zero complaints.

**As-of rule.** Every feature function takes `as_of` and may only read rows with `date_added < as_of`. The leakage test cuts the raw files at a past date, rebuilds, and compares.

**Peer score.** Peers share the component group and are within 1 model year of age and in the same volume band by total complaints. `z = (n_new - peer mean) / sqrt(peer variance + 1)`, with peers from earlier months only.

**Label.** 1 if a recall for the same vehicle and component group is reported in the 6 months after `as_of`.

**Splits.** Train January 2010 to June 2021, validate January 2022 to June 2023, test January 2024 to December 2025. The gaps keep labels from reaching across.

**Alerts.** Each month, rank all rows and take the top 50. Drop repeat alerts for the same vehicle and component within 6 months. Bootstrap by vehicle for intervals.

## 7. Environment variables

"Human" means a person must create the value. Everything else has a working default in `.env.example`.

| Variable | Purpose | Who | Where it goes |
|---|---|---|---|
| `RAW_ROOT` | Local folder or blob URL | Default `data/raw` | `.env` |
| `AZURE_SUBSCRIPTION_ID` | Deployment | Human, M5 | `.env` |
| `AZURE_LOCATION` | Region | Default `eastus2` | `.env` |
| `SQL_SERVER` | Azure SQL host | Created by Bicep | Function settings |
| `SQL_DATABASE` | Database name | Default `radar` | Function settings |

## 8. Commands

| Command | What it does |
|---|---|
| `make setup` | Packages and hooks |
| `make verify` | Lint, unit tests, small panel, leakage test on fixtures |
| `make demo` | Show the monthly list for one past month on sample data |
| `make load` | Download and load all files locally |
| `make panel` | Build the full panel |
| `make evaluate` | Run validation. `FINAL=1` runs the test years once and logs it |
| `make deploy / make destroy` | Azure through Bicep |
| `make release-check` | Fresh clone, full verify, README numbers against result files, AI assistance note, secrets scan |
| `make clean-data` | List downloaded and rebuilt data with sizes, then delete it. Results and fixtures stay |

## 9. Testing

- **Layout:** field count and types on fixtures, stray quotes, bad dates.
- **Panel:** duplicate complaints, zero months, recall-month cutoff, split gaps.
- **Leakage:** AC1, plus a planted future complaint that must not change any feature.
- **Load:** running the same file twice adds no rows.

## 10. Failure handling

| What goes wrong | What the system does |
|---|---|
| File not updated or half written | Compare size and hash; skip and retry later |
| Layout changes | Field-count check fails the load before writing |
| Function times out | Download goes to blob first; a second function loads it in chunks |
| Database paused | First connection retries for 2 minutes |

## 11. Decisions already made

| Decision | Why | Reconsider when |
|---|---|---|
| Local model, cloud pipeline | Training needs no cloud, and credits last longer |  |
| Managed identity for the database | No database password to store |  |
| Component map by hand | Short, reviewable and explainable | The map passes 2% "other" |

## 12. Cost and limits

$0 target with student credits. Use the free Azure SQL offer if the region has it, or serverless with auto-pause. Set a $10 budget alert.

Downloaded and rebuilt data stays in `data/`, out of git. `make clean-data` frees that space once the results are saved.

## 13. Extension points

New work goes through these, so what already works keeps working.

| To add | Do this | Keep stable |
|---|---|---|
| Feature | Add a function that takes `as_of` | The leakage test must cover it |
| Model | Add a class with `fit` and `score` | Same rows, same splits |
| Component group | Edit `component_map.csv` | Every raw value maps to one group |
