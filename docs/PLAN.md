# Plan

Resume at the first unchecked item. Raw files, warehouse and panel live in `data/` (not in git);
`make load panel` rebuilds them in about 5 minutes.

- [x] M0 Files: loader, layouts, gate (started 2026-12-28 01:41 UTC)
- [x] M1 Panel: component map, monthly panel, labels, leakage test
- [x] M2 Baseline: peer z-score on validation years
- [x] M3 Models: logistic regression, gradient boosting, ablation, freeze choices
- [x] M4 Test: one run on 2024 to 2025, cases, page
- [ ] M5 Azure: Functions, Blob, SQL, Bicep (deploy needs the owner's sign-in)
- [ ] M6 Publish: README, release check, tag

Open: M5, the Azure deployment, and its 14 daily runs. The owner reviewed the map and results on
December 28.
Times (UTC, December 28): started 01:41, test run committed 02:02, code complete 02:05.
