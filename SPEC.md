# Recall Radar: spec

> Tests whether an unusual rise in driver complaints about one part predicts a safety recall.

**Project 7 of 30** · Data engineering · Repo: `recall-radar` · Spec version 3, December 27, 2026

This file is the single source of truth for what to build and what "done" means. How it's built is in `ARCHITECTURE.md`.

## 1. Overview

Drivers complain to the federal safety agency (NHTSA) before many recalls. This project watches complaints by vehicle and part, flags unusual rises, and tests on later years whether those flags came before real recalls.

**The question:** can complaint patterns predict a recall within six months, and how many false alarms come with each correct one?

**Output:** a tested alert list, precision at a fixed number of alerts, and typical warning time.

**Audience:** data and ML recruiters. It shows time-aware modeling and a daily Azure job.

## 2. Goals

- **G1.** Load complaints, recalls and investigations daily and keep them queryable.
- **G2.** Build a monthly panel that only uses what was known at the time.
- **G3.** Compare a simple threshold with two models on years none of them saw.
- **G4.** Report results the way a safety analyst would use them: a short list each month.
- **G5.** Show results with and without open investigations, which give much of the answer away.

## 3. Non-goals

- Telling drivers whether a car is safe.
- Estimating defect rates. Sales figures aren't in the data.
- Tires, child seats and equipment. Vehicles only.
- Reading complaint text with a language model in version 1.

## 4. Deliverables

1. Azure pipeline: daily pull, blob storage, SQL tables.
2. Panel builder with an as-of date, plus a leakage test.
3. Three compared methods and one evaluation on 2024 to 2025.
4. Page with monthly alerts, results and three case studies, one of them a miss.
5. Published component map.

## 5. Acceptance criteria

The project is done when every row is true, with evidence in `docs/RESULTS.md`. Thresholds are targets to test against, not results. If one is missed, publish the measured value and the reason.

| ID | Must be true | How it is checked | Type |
|---|---|---|---|
| AC1 | Rebuilding features as of a past date gives the same values as the panel | Leakage test on 24 random months | Build |
| AC2 | Precision in the top 50 alerts a month, recall and median warning time are published for 2024 to 2025 | `make evaluate`, run once on the test years | Build |
| AC3 | All three methods are compared on the same rows, with intervals | Results table | Build |
| AC4 | Results appear with and without the investigation feature | Two result columns | Build |
| AC5 | Three case studies are written, including one miss | `docs/cases.md` | Build |
| AC6 | The daily job runs on Azure for 14 days, and a rerun adds nothing | Function log and row counts | Time |
| AC7 | Every free-text component maps to one group, with at most 2% in "other" | Map coverage report | Build |

**Time** rows need days on the calendar. They start as early as possible and keep counting after publishing. The README shows progress, such as "9 of 14 days", until they finish.

## 6. Build plan

**Build this as fast as quality allows.** There's no deadline and no padding. It's ready when the rows in section 5 are met, whether that takes 30 minutes or two days, and nothing in section 5 gets cut to save time.

| Part | Estimate |
|---|---|
| Building, including tests and fixes | 45 to 60 minutes |
| Runs unattended | 1 hour: file loads and model runs |
| Owner's time | 45 minutes: Azure for Students, reviewing the component map |
| Ready to publish | Same day |
| Keeps counting afterward | 14 days of the Azure job |

These are estimates made before building. They leave out pauses for usage limits. Building and unattended runs overlap. Actual times go in `docs/PLAN.md`.

**Fastest order:** get the Azure job running early, right after the loader works, so its 14 days start counting while the models are built.

| ID | Milestone | Work | Done when |
|---|---|---|---|
| M0 | Files | Load complaints and recalls locally. Check the layout, duplicates and the join. Count recalls with 10 or more earlier complaints | A known recall can be matched to its complaints, and the gate count is known |
| M1 | Panel | Component map, monthly panel, labels, leakage test | AC1 and AC7 pass |
| M2 | Baseline | Peer z-score threshold, evaluated on validation years | A precision curve exists |
| M3 | Models | Logistic regression, gradient boosting, ablation | Choices are frozen on validation data |
| M4 | Test | One run on 2024 to 2025, cases, page | AC2 to AC5 pass |
| M5 | Azure | Functions, Blob, SQL, Bicep, daily run | The first daily run loads real files, and AC6 has started counting |
| M6 | **Publish** | README, final check from a fresh clone, tag `v1.0.0` | Every Build row has evidence, `make release-check` passes, and the owner makes the repo public |

**M0 is a gate.** Go if at least 300 recalls from 2010 to 2025 match a vehicle and component group with 10 or more earlier complaints. If fewer, predict by make, model and component, ignoring year.

## 7. Rules for data and claims

- Use the date a complaint was added to the file, never the date of failure. Only the first was knowable.
- News of a recall causes complaints. All features stop before the recall's report date.
- Say "unusual rise in complaints", not "defect". Never call a vehicle unsafe.
- Don't publish complaint text, partial vehicle numbers, or cities.

## 8. Changes from the original plan

| Plan said | Now | Why |
|---|---|---|
| Train to 2021, tune 2022 to 2023, test 2024 to 2025 | Added a 6-month gap before each split | A label looks 6 months ahead, so late training rows would see into the next period |
| Drop rows after the first recall | Also drop the recall month itself | That month mixes before and after |
| Azure from the start | Local first, Azure last | The model is the risk; the $100 student credit lasts 12 months |

## 9. Decisions open to the owner

- **Azure for Students.** Default: use it. It needs a university email and gives $100 for 12 months. Version 1.0.0 is published first, and the README counts the job's days once it is deployed.

## 10. Later versions

The project is complete without these. Each can be added at any time, in any order. `ARCHITECTURE.md` section 13 shows where each kind of change goes.

| Feature | What it adds | Where it plugs in |
|---|---|---|
| Complaint text | Themes such as "stalls on highway" | New feature file; the as-of rule applies |
| Live alert list | This month's unusual rises | Reads the latest panel month |
| More years of testing | A rolling yearly test | `evaluate.py` takes other split dates |
| Sales data | True rates instead of peer comparison | New exposure column in the panel |
