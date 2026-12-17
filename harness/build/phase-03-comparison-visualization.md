# Phase 3 — Comparison and visualization

Status: **COMPLETE FOR THE APPROVED SCOPE; EXACT-COMMIT THREE-SYSTEM HOSTED CI GATE MET** for delivery commit `3a8b3efeffd58493d3fa2dfd0b5b4267404c4674` in [run `43710857587`](https://github.com/NorbertSzala/LoanSim/actions/runs/43710857587). The owner requested Phase 3 and approved six material choices on 2026-11-08, then approved full named-set view restoration on 2026-11-11. Source: `docs/source-requirements.md` §§11, 15.1, 15.4–15.5, 32; `docs/analysis-requirements.md`; `harness/decision-log.md`.

## Objective, scope, and non-goals

Compare named scenarios, payment and balance paths, interest, charges, duration, and assumptions. Add interactive comparison charts, cost waterfall, sensitivity views, grouping/filtering, and a synchronized dashboard. Exclude optimization ranking and forecast claims.

## Dependencies and milestones

Depends on reproducible Phase 1 results and Phase 2 scenario persistence. Implemented milestones: (1) comparison projection and baseline comparability rules; (2) synchronized result tables, colored and patterned Qt plots, and named comparison sets; (3) financing-cost waterfall and fixed-rate/regular-extra sensitivity grid; (4) offscreen regression, reconciliation, migration, edit-refresh, and missing-data tests. Local verification and the exact-delivery-commit hosted gate passed.

## Expected files and tests

Implemented `src/loansim/analysis/comparison.py`, `sensitivity.py`, and scoped instructions; `data/repository.py` schemas 3–5; and Qt comparison, chart, waterfall, history, and sensitivity views. New regression files cover analysis and GUI behavior, while repository tests cover versioned SQLite sets, full view restoration, groups, and labels. A local representative benchmark projected and displayed 12 scenarios of 360 months each (4332 table rows) in 0.198 s on one macOS development machine; this is not a cross-platform performance guarantee.

## Acceptance, risks, and owner questions

Acceptance requires synchronized, readable views whose values match validated engine results and disclose assumptions, including each scenario's value for a differing input. Direct financing-cost deltas require matching purchase loan, start date, currency, modeled charges, convention, and engine version; other differences remain visible. The default graph is balance by loan month with dates in the table. Named sets restore member order, metric, axis, visibility, and name; pre-schema-5 sets use the defaults. Color plus line pattern and numeric values identify series. The waterfall separates interest and credit charges from purchase principal and acquisition costs and discloses initial debt including financed charges. The 225-cell maximum sensitivity grid varies hypothetical fixed annual rates and monthly extra principal, preserves remaining inputs, and labels infeasible cells N/D with a reason. Missing members of saved sets remain visible as N/D. All approved Phase 3 policies are recorded; no material Phase 3 owner choice remains open. Risks remain false comparability, misleading scales, Qt native readability, and hosted compatibility. Phase 4 ranking and forecast claims remain excluded.
