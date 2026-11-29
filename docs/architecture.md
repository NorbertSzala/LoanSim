# Planned architecture

This map derives from `source-requirements.md` sections 21–26. Phase 0 implemented the package entry point, Phase 1 added a deterministic I/O-free `core`, Phase 2 added the single-scenario `gui` and local SQLite `data` boundaries, and Phase 3 added pure comparison and sensitivity projections in `analysis` plus GUI views. Phase 4 added pure risk, stress, break-even, and optimization analysis with associated views. Phase 5 adds PDF and XLSX reporting around validated snapshots. Providers remain a planned interface.

| Planned boundary | Responsibility | Must not own |
| --- | --- | --- |
| `core` | Typed financial inputs and deterministic repayment, interest, overpayment, cost, and simplified effective-rate calculations under explicit conventions. | GUI, database, provider I/O, full RRSO, or invented conventions. |
| `analysis` | Project saved results, identify assumption differences, guard cost deltas, and run explicit hypothetical sensitivity cells through `core`. Phase 4 adds transparent risk, break-even, and optimization calculations under approved choices. | Hidden financial formulas, Qt, SQLite connections, or opaque recommendations. |
| `data` | SQLite persistence, schema versions, simulation history, exact input/result snapshots, and integrity checks. | Financial business rules. |
| `providers` | Verified external or imported rate series with source, dates, units, and missing-data policies. | GUI state or fabricated observations. |
| `reporting` | A reconciled report document, optional analysis sections bound to their financial inputs, PDF and XLSX presentation, and atomic file writes with provenance. | Independent recalculation of loan formulas or Qt dialogs. |
| `gui` | PySide6 input, validation feedback, charts, and user interactions. | Financial formulas or blocking I/O on the main thread. |

The dependency direction is `gui` calling `analysis` and `reporting`, while `reporting` consumes validated `data` snapshots and `analysis.comparison` projections. The format writers never call `core.simulate`. Phase 5 uses ReportLab with a bundled Noto Sans font for PDF and `openpyxl` for XLSX. `providers` remains unimplemented.

Nested `AGENTS.md` files cover `gui`, `tests`, `core`, `data`, `analysis`, and `reporting`. The root policy applies to every module; nested guidance adds only domain-specific tests and invariants.

Phase 2 uses `QThreadPool` for calculation and database operations while `core` remains independent of Qt and I/O. Phase 3 also loads comparisons and evaluates sensitivity grids in workers. Phase 4 runs stress, saved-scenario risk comparison, break-even, optimization, and risk sensitivity workloads in workers. Phase 5 generates report bytes and writes files in the same worker pool; Qt selects the destination and confirms replacement on the UI thread. `analysis` reads immutable result snapshots and calls `core.simulate` for explicit grid cells; it does not access a database or Qt. SQLite schema 3 stores groups and named comparison selections, schema 4 adds custom scenario labels, and schema 5 retains comparison metric, axis, and series visibility separately from financial snapshots. Snapshots retain the engine's calculation-convention identifier. Provider licensing remains open for Phase 6.
