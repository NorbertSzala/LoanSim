# Planned architecture

This map derives from `source-requirements.md` sections 21–26. Phase 0 implemented the package entry point, Phase 1 added a deterministic I/O-free `core`, Phase 2 added the single-scenario `gui` and local SQLite `data` boundaries, and Phase 3 added pure comparison and sensitivity projections in `analysis` plus GUI views. Phase 4 is authorized for pure risk, stress, break-even, and optimization analysis with associated views under recorded owner choices. Providers and reporting remain planned interfaces.

| Planned boundary | Responsibility | Must not own |
| --- | --- | --- |
| `core` | Typed financial inputs and deterministic repayment, interest, overpayment, cost, and simplified effective-rate calculations under explicit conventions. | GUI, database, provider I/O, full RRSO, or invented conventions. |
| `analysis` | Project saved results, identify assumption differences, guard cost deltas, and run explicit hypothetical sensitivity cells through `core`. Phase 4 adds transparent risk, break-even, and optimization calculations under approved choices. | Hidden financial formulas, Qt, SQLite connections, or opaque recommendations. |
| `data` | SQLite persistence, schema versions, simulation history, exact input/result snapshots, and integrity checks. | Financial business rules. |
| `providers` | Verified external or imported rate series with source, dates, units, and missing-data policies. | GUI state or fabricated observations. |
| `reporting` | PDF and XLSX presentation of validated engine results with provenance. | Independent recalculation of loan formulas. |
| `gui` | PySide6 input, validation feedback, charts, and user interactions. | Financial formulas or blocking I/O on the main thread. |

The intended dependency direction is `gui`, `reporting`, and `analysis` consuming validated `core` results; `data` and `providers` provide explicit I/O boundaries. The exact package interfaces and dependency library choices are future architectural decisions. The preferred stack in the source is a proposal, not permission to install every library.

Nested `AGENTS.md` files cover `gui`, `tests`, `core`, `data`, and `analysis`. The root policy applies to every module; nested guidance adds only domain-specific tests and invariants.

Phase 2 uses `QThreadPool` for calculation and database operations while `core` remains independent of Qt and I/O. Phase 3 also loads comparisons and evaluates sensitivity grids in workers. Phase 4 runs stress, saved-scenario risk comparison, break-even, optimization, and risk sensitivity workloads in workers. `analysis` reads immutable result snapshots and calls `core.simulate` for explicit grid cells; it does not access a database or Qt. SQLite schema 3 stores groups and named comparison selections, schema 4 adds custom scenario labels, and schema 5 retains comparison metric, axis, and series visibility separately from financial snapshots. Snapshots retain the engine's calculation-convention identifier. Provider licensing and reporting boundaries remain open for their authorized phases.
