# Phase 6 — Historical data and providers

Status: **COMPLETE for approved local scope at delivery commit `46463b9429a20408d783c3bdc85e40bce665e5e2`; hosted [run `46320475957`](https://github.com/NorbertSzala/LoanSim/actions/runs/46320475957) passed on Ubuntu, macOS, and Windows. Automatic external-provider rights and access remain open.** Source: `docs/source-requirements.md` §§19–20, 35; `docs/data-sources.md`.

## Objective, scope, and non-goals

Add local CSV import, verified rate-provider interfaces, offline cache, and reproducible backtesting with explicit observation/proxy/forecast provenance. Do not fabricate historical data or require a live service for ordinary simulation.

## Dependencies and milestones

Depends on rate-path engine support, persistence, and approved source licenses/index conventions. Milestones: (1) source/legal verification and data contract; (2) CSV and local fixtures; (3) approved providers; (4) backtesting and reproducibility checks. The Phase 1 engine requires a complete monthly series and rejects historical observations published after the model period begins. The owner approved selecting the latest value published before each model period begins, with the monthly-reset simplification disclosed.

## Expected files and tests

The local `src/loansim/providers/` contract and `providers/AGENTS.md` distinguish observed, preproduction, reconstructed, proxy, synthetic, and forecast values; they preserve the user-declared source and a content hash without claiming that a user source is verified. The strict CSV parser, immutable SQLite version table, monthly observation selector, scenario link, guarded version deletion, core-backed backtest, desktop controls, and readable PDF/XLSX provenance are implemented locally. Tests cover invalid CSV, missing/revised observations, offline operation, versioning, data provenance, and no false historical POLSTR claims. Network outages do not apply until an automatic provider is separately approved.

## Acceptance, risks, and owner questions

Acceptance requires traceable observations and repeatable backtests without invented values. Risks: licensing breaches, mislabeled proxies, silent gaps. Approved rules: one documented UTF-8 CSV template with ISO dates and percent units, no automatic source retrieval without verified rights/access, latest pre-period publication for a disclosed monthly reset, rejection of values older than 31 days with no automatic proxies, immutable hash-identified versions retained until explicit deletion, and backtest wording as a user-assumption simulation. Future provider access rights remain open. Phase 6 delivery commit `46463b9429a20408d783c3bdc85e40bce665e5e2` passed the exact-commit Ubuntu, macOS, and Windows gate in [run `46320475957`](https://github.com/NorbertSzala/LoanSim/actions/runs/46320475957).

## Source review recorded at authorization

GPW Benchmark lists [WIBOR historical data](https://gpwbenchmark.pl/roczne). Its page distinguishes GPW-calculated data from 2017-06-30 and earlier data supplied by ACI Polska. The page states that 2000–2005 Refinitiv data may not be used for other purposes without prior written consent; public display is not a reusable-data license. GPW Benchmark describes [POLSTR history](https://gpwbenchmark.pl/dane_historyczne) before its first 2025-05-30 index date as preproduction history, not live observations from 2003. The [NBP Web API](https://api.nbp.pl/) documents currency rates and gold prices, not policy interest rates. These findings do not approve any automated retrieval or redistribution. See `docs/data-sources.md` for the source register and open questions.

## Implementation sequence and file boundaries

The following tasks are ordered so each behavioral change can receive a failing test, a focused passing test, and then a regression run. The owner-approved CSV, freshness, and retention rules are specified in `docs/data-sources.md`. Do not add a GPW Benchmark or NBP network adapter without a separately verified access method and rights.

| Task | Files | Observable acceptance |
| --- | --- | --- |
| 1. Typed source contract (local work complete) | `src/loansim/providers/AGENTS.md`, `src/loansim/providers/__init__.py`, `src/loansim/providers/models.py`, `tests/test_providers_models.py` | Exact Decimal observations, dates, source claim, hash, and distinct observed/preproduction/reconstructed/proxy/synthetic/forecast kinds survive validation; duplicate versions and malformed provenance fail. |
| 2. Strict local CSV provider (local work complete) | `src/loansim/providers/csv_provider.py`, `tests/test_providers_csv.py`, `docs/data-sources.md` | An approved template imports without network access; malformed encoding, dates, units, percentages, duplicates, and rows fail with row-specific errors; the raw file hash is retained. |
| 3. Monthly selection (local work complete) | `src/loansim/providers/monthly.py`, `tests/test_providers_monthly.py`, `src/loansim/providers/csv_provider.py`, `tests/test_providers_csv.py` | For each modeled month select the newest observation date available before the start and its latest revision; reject unavailable or over-age values; preserve the chosen identity and disclose a monthly reset. False production POLSTR history is rejected. |
| 4. Durable local versions and scenario binding (local work complete) | `src/loansim/data/repository.py`, `tests/test_data_repository.py` | Schema versions 6 and 7 preserve older records, imported bytes and hashes; scenario saves validate the link, and linked versions cannot be deleted. |
| 5. Backtest projection (local work complete) | `src/loansim/analysis/backtest.py`, `tests/test_analysis_backtest.py` | Run the existing `core` engine on historical monthly inputs and user-entered loan terms, margin, and charges; identify observed versus modeled periods and label the result as an assumption-based simulation, not a recovered bank product. |
| 6. Desktop workflow (local work complete) | `src/loansim/gui/historical_view.py`, `src/loansim/gui/main_window.py`, `src/loansim/gui/scenario_form.py`, `src/loansim/gui/strings.py`, `tests/test_gui_historical.py` | Import, inspect, select a historical start date, run in a worker, inspect the monthly source table and missing-data reason, and save/reopen a scenario without blocking or discarding existing form input. |
| 7. Report provenance and final checks (approved local scope complete) | `src/loansim/reporting/document.py`, `src/loansim/reporting/pdf.py`, `src/loansim/reporting/xlsx.py`, format tests, `docs/architecture.md`, `docs/requirements-traceability.md`, `harness/status.md`, `harness/build-log.md` | PDF/XLSX carry the exact series/version and historical classification; parsed artifacts and local tests reconcile to the saved result; hosted Ubuntu, macOS, and Windows jobs passed for delivery commit `46463b9` in run `46320475957`. |
