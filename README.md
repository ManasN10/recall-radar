# Recall Radar

**Can driver complaints predict a safety recall within six months? Only weakly.** The best of three
methods was right about once in 10 alerts on two years of data it had not seen.

- **9.8%** of its alerts came before a recall, against 0.18% for a row picked at random.
- **8.1%** of the recalled vehicle and part pairs it could have caught, it caught.
- **71 days** was the median warning.

```mermaid
flowchart LR
  N[NHTSA daily files] --> L[Loader] --> W[(Warehouse)] --> P[Monthly panel] --> M[Three methods] --> R[Results page]
```

Each month, every method lists the 50 vehicle and part pairs with the most unusual complaints. An
alert is correct if a recall of that part on that vehicle is reported in the next six months.

## Results, 2024 to 2025

The test years were scored once, with settings chosen on earlier years.

| Method | Precision | 95% range | Recall | Median warning |
|---|---|---|---|---|
| Peer threshold, with investigations | 7.8% | 4.6% to 11.6% | 6.4% | 82 days |
| Peer threshold, without | 7.1% | 4.3% to 10.6% | 5.8% | 82 days |
| Logistic regression, with investigations | 9.8% | 6.0% to 15.1% | 8.1% | 71 days |
| Logistic regression, without | 7.8% | 5.1% to 11.0% | 6.4% | 70 days |
| Gradient boosting, with investigations | 8.7% | 5.4% to 13.1% | 7.1% | 57.5 days |
| Gradient boosting, without | 6.7% | 4.6% to 9.0% | 5.5% | 72.5 days |

"With investigations" means the method could see whether NHTSA already had an open investigation.

## Run it

```sh
make setup
make demo      # one past month's list, from the 2,000-row sample
make verify    # lint, types and tests, no accounts needed
```

`make load panel leakage evaluate` rebuilds everything from NHTSA's files. That takes about 15 minutes
and 1 GB of disk. To see the results page, open `site/index.html`.

## How sure is this?

- **No method clearly wins.** The ranges overlap. Gradient boosting without investigations was best on
  the validation years and last on the test years.
- **A few big recalls matter a lot.** One GM engine recall accounts for 32 of the best method's 118
  correct alerts. The ranges above resample whole make and part groups to allow for that. This was
  added after the test run; the narrower planned intervals are in `results/test.json`.
- **Nothing from the future gets in.** 24 random past months were rebuilt from files cut at that date,
  and every value matched the 22.7 million row panel. One gap remains: NHTSA has renamed some makes,
  models and parts in old records, so today's files aren't exactly what an analyst saw then.
- **Most recalls are out of reach.** Of 2,195 recalls in the test window, only 476 covered a vehicle and
  part with an earlier complaint. From 2010 to 2025, 1,215 recalls had 10 or more.
- **Some complaints name no part.** NHTSA files 5.5% of complaint rows as "unknown or other". They count
  toward a vehicle's total but can't raise an alert.
- An alert is an unusual rise in complaints. It says nothing about whether a vehicle is safe.

[Three cases](docs/cases.md), one of them a miss, show what this looks like up close.

## The Azure job

The daily job is written but not deployed yet: **0 of 14 days** have run. One function copies new files
to blob storage, and a second merges them into Azure SQL. Its database step has been tested on a local
SQL Server. `make deploy` creates everything and `make destroy` removes it.

## What went wrong

- Loading the same files a second time crashed, because DuckDB blocks a connection while a result is
  unread. A test now reopens and reloads the warehouse.
- NHTSA had split its recalls file in two, so the old address was gone. Both halves are loaded.
- The planned intervals were too narrow, because one recall can cover dozens of vehicles. A wider range
  now sits beside them.

## What could come next

Themes from the complaint text, a live list for the current month, a rolling yearly test, and sales
figures to turn counts into rates.

## Sources

[NHTSA complaint, recall and investigation files](https://www.nhtsa.gov/nhtsa-datasets-and-apis),
downloaded December 27, 2026. No complaint text, partial vehicle numbers or cities are published here.
Choices and their reasons are in [docs/DECISIONS.md](docs/DECISIONS.md).

## AI assistance

Built with help from Claude (Anthropic) via Claude Code; I reviewed, tested and verified the code and results.
