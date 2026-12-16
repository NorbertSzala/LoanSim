# Data, history, providers, and reporting

Source: `source-requirements.md` sections 16–20 and the separately approved Phase 7 scope. Phases 2–3 added SQLite history and comparisons, Phase 5 added reports, and Phase 6 added local historical-rate data.

## Persistence

The Phase 2 SQLite history retains a UUID, name, color, notes, UTC-aware creation and modification times, the exact original form state and locks, derived-value explanations, validated terms, rate and overpayment assumptions, classified charges, the convention ID, package version, and the complete result snapshot. The JSON codec allowlists core types and preserves `Decimal` and date values exactly. Schema version 2 migrates version 1 transactionally, preserves previous rows, and adds an engine-version field and SHA-256 snapshot integrity value. Phase 3 schema version 3 transactionally adds a scenario group and a separate named-comparison-set table; version 4 adds custom scenario labels; version 5 adds the selected plot metric, horizontal axis, and visible scenario IDs to named sets. Existing sets receive balance-by-loan-month and all-members-visible defaults. A set retains ordered scenario IDs; a later scenario deletion does not silently rewrite that set, so reopening displays the missing member as N/D while retaining its saved visibility state. Newer schema versions are rejected. Reopen shows a saved result without silent recalculation. Scenario updates explicitly distinguish metadata-only edits, which preserve the historical engine version, from recalculations, which stamp the current engine version even if results are numerically identical. A saved form state that cannot be restored leaves the current form intact and produces a visible error without deleting the record. Duplicate creates a new ID and retains the group and labels; deletion requires confirmation. No automatic retention cleanup occurs.

Phase 6 schema version 6 stores exact imported CSV bytes under their SHA-256 hash; version 7 links a saved historical scenario to its imported version. Imports are immutable and retained until explicit deletion. A linked version cannot be deleted until all scenarios using it are removed. Both migrations are transactional and preserve earlier records.

Phase 7 schema version 8 stores independent input-only scenario templates and their optional exact CSV-version links. The time-value analysis adds no schema migration or stored assumptions: its two annual effective rates and calculated section exist only in the current GUI session and optional export.

The historical backtest calls the existing core engine with the selected monthly rate path and user-entered loan assumptions. The saved original inputs contain the source hash, source verification status, classifications, as-of date, monthly mapping rule, and counts of historical and constant-future periods. The report document presents these fields as readable assumptions in both PDF and XLSX alongside the observation/publication dates. The result is explicitly a simulation under user assumptions, not a reconstruction of a bank product.

Edits to only the scenario name, color, or notes update both the SQLite metadata columns and the original-input metadata inside the snapshot. They retain the historical result, derived provenance, and engine version. Financial input edits require a fresh calculation before saving a replacement result.

## XLSX and PDF

Both exports are required in the reporting phase. XLSX should contain a readable summary, assumptions, repayment schedule, cost and scenario comparisons, provenance, methodology, and limitations. Use `openpyxl` unless an alternative is justified and approved. Validate workbook structure and exported computed values; writing formulas alone does not prove recalculation.

PDF should contain readable financial tables, charts where relevant, assumptions, provenance, limitations, Unicode and Polish characters, and consistent financial formatting. Choose a maintained library when implementation is authorized. Do not include unlicensed fonts. Parse and visually inspect representative output where practical, and reconcile financial totals with the engine.

The optional Phase 7 time-value section in either format uses an already reconciled analysis outcome. It states both entered rates, the signed net borrowing-cash-flow interpretation, model-month timing, and the zero-rate nominal cost. Its period-zero and monthly rows show rounded display values; the signed total uses unrounded discounted values before final cent rounding. The section binds to the exact saved snapshot, and export reloads the scenario to reject a stale or deleted source. See `time-value-analysis.md`.

## Reference-rate data and historical analysis

Phase 6 uses local CSV. Automatic GPW Benchmark or NBP retrieval remains gated by source and licensing verification. Each series needs index definition, source, units, observation and publication dates when available, missing-value policy, and data version. Core simulation must work offline. Historical observations, reconstructed indices, proxies, synthetic paths, and forecasts must remain distinctly labeled. Modern POLSTR observations must never be represented as actual 2003 data.

## Open decisions

Phase 2 retention, deletion, snapshot, and chart choices were approved on 2026-11-01, and Phase 5 report choices were approved in November 2026. Phase 6's local CSV, monthly mapping, strict gaps, immutable versions, and backtest interpretation were approved on 2026-11-29. Automatic provider licenses and access methods remain open; no automatic historical proxy is approved.
