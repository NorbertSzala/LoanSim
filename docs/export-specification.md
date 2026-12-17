# Reporting and export specification

Source: `source-requirements.md` §§17–18 and 34. Phase 5 was authorized on 2026-11-21. The owner-approved report choices below are recorded in `harness/decision-log.md`.

## Required outputs

XLSX and PDF must show scenario identity, inputs, assumptions and conventions, payment schedule, cost totals, comparisons where applicable, source provenance, methodology, and limitations. Use clear financial units and currency. A generated XLSX formula is not evidence that spreadsheet software recalculated it. Reports must not relabel simplified RRSO as legal RRSO or omit material cost scope.

## Verification plan

Open and parse representative files; inspect sheet/page structure, displayed values, formulas where used, dates, Unicode and Polish characters, and currency formatting. Independently reconcile exported totals and representative payment rows with validated engine results. Visually inspect representative PDFs. Test partial or failed writes and avoid replacing user files without an explicit user action.

## Approved Phase 5 presentation and file behavior

Both PDF and XLSX start with a summary and assumptions and include the complete monthly payment schedule. A report for multiple selected scenarios includes a comparison table. Both formats include a principal-balance chart and a financing-cost breakdown chart. Preserve exact validated snapshot values rather than recalculating the loan or relying on spreadsheet formulas for totals. A destination file may be replaced only after an explicit GUI confirmation; write to a temporary sibling and replace atomically after successful generation.

The single-scenario export uses the current valid calculation and may be requested before that calculation is saved; label its source as unsaved. A comparison export uses the selected saved scenarios and identifies missing members. Optional Phase 4 risk, stress, sensitivity, optimization, and break-even results may be included only when their bound inputs still match the exported scenario or comparison; each section names its hypothetical inputs, objective, constraints, and unavailable values. Exclude stale or unrun analyses without suggesting they were performed.

Generate PDF with the open-source ReportLab toolkit and bundle a static Noto Sans font under the SIL Open Font License 1.1 with the font license text. The [ReportLab licensing FAQ](https://docs.reportlab.com/developerfaqs/) describes the open-source toolkit as BSD licensed; the [Noto font repository](https://github.com/notofonts/latin-greek-cyrillic) states SIL OFL 1.1. Use `openpyxl` for XLSX as directed by source §17.

XLSX values with more than 15 significant decimal digits are stored as exact text, highlighted in yellow, and marked with a cell comment and a visible workbook note. Other decimal values remain numeric. The chart source uses separately labeled approximate numeric values where exact text cannot be charted; those chart values are for visual interpretation and must not replace the exact report amounts.

The owner approved this exact Polish disclosure for both formats: “Wyniki są szacunkową symulacją według opisanych założeń, nie ofertą kredytową. Mogą różnić się od harmonogramu banku. Uproszczony wskaźnik roczny nie jest ustawowym RRSO.” The report must also disclose the actual cost scope, rate-path provenance, calculation convention, and saved engine version rather than implying a bank quote or forecast.

## Implemented Phase 5 boundary

`reporting.document` reconciles every selected stored result through the existing comparison projection before either writer consumes it. Its optional analysis sections carry the financial snapshot and saved-scenario identity used to create them. A section with a different baseline is omitted. PDF and XLSX render the same document without independently simulating the loan. User-controlled XLSX text is written as literal cells, including strings resembling formulas.

Historical rate observations in the typed rate plan are listed separately in both formats with the index, margin, source, observation date, and publication date. Monetary risk-analysis headings identify PLN. A break-even export captures the slice selected in the GUI at the time of the export request and prints its sampled crossing intervals or the absence of crossings alongside the grid.

The Qt save dialog handles destination selection and asks with a default **No** before replacing an existing file. Rendering and writing run in a worker. `reporting.file` creates a complete temporary sibling, then publishes a new destination only if it is still absent or atomically replaces it after explicit confirmation. The temporary file is removed on failure. A comparison with a missing saved member is not exportable until refreshed. Phase 5 delivery commit `36619ae301e3aabc2017fa19549bc49fc72543da` passed the exact-commit Ubuntu, macOS, and Windows gate in [run `46297150439`](https://github.com/NorbertSzala/LoanSim/actions/runs/46297150439).
