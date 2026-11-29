# Historical data and provider specification

Source: `source-requirements.md` §§19–20. Phase 6 was authorized on 2026-11-29. No provider endpoint, license, or historical value is approved here.

## Required record and provenance

Each rate observation or imported row must identify the index and tenor, numerical value and units, observation date, publication date if available, effective interval, source name and retrieval/import time, source version or file hash, and any transformation. Missing, revised, proxy, reconstructed, synthetic, and forecast values must have distinct labels. The calculation input must preserve which observations and missing-data rule produced it.

## Planned behavior and tests

Offline simulation must remain possible from explicit local inputs. CSV import needs schema, encoding, decimal-separator, date, duplicate, order, and missing-value validation. Future POLSTR, WIBOR, and relevant NBP integrations require source and license verification before use; 2003 POLSTR must never be presented as actual historical observation. Test with local fixtures and mocked provider responses, including unavailable service, revisions, gaps, and reproducibility after reopening a scenario. A live provider is never required for the deterministic test suite.

## Owner decisions before implementation

The owner approved local CSV first and deferred automatic external access until rights and the retrieval method are verified. For the current monthly model, choose the latest value published before each model period starts and disclose a monthly reset. Reject a missing or more-than-31-day-old publication without an automatic proxy. Preserve each import as an immutable hash-identified version until explicit user deletion, and call backtesting a simulation under user-supplied loan assumptions. Contract-specific 3M/6M reset rules are not approved.

The local CSV v1 template is UTF-8 with a header and comma-separated fields. The fields are `index_name,tenor,index_definition,source_name,observed_on,published_on,annual_percent,kind`. Dates use `YYYY-MM-DD`; `annual_percent` uses a decimal point and percent units, so `3.5` means 3.5% and is stored as the exact annual fraction `0.035`. Each row declares one observation and its classification (`observed`, `preproduction`, `reconstructed`, `proxy`, `synthetic`, or `forecast`). Identity fields must match across rows. Rows are ordered by observation date and then publication date; a later publication for the same observation date is retained as a separate revision, while duplicate date pairs fail. A file hash identifies its exact bytes; a user-declared source remains unverified. The parser never guesses a separator, encoding, date convention, or unit. Monthly selection requires a publication date, so a blank `published_on` can be retained in a source row but cannot establish a historical monthly rate.

Example template row (fictional index and value; never use it as real market history):

```csv
index_name,tenor,index_definition,source_name,observed_on,published_on,annual_percent,kind
TEST INDEX,1M,Fictional annual index,Unverified example,2025-01-02,2025-01-03,3.5,synthetic
```

At each modeled month start, select the latest observation date already published strictly before that date, and the latest published revision for that observation. Reject a selected publication more than 31 calendar days old. A later correction to an older observation does not supersede a newer observation. Do not infer missing historical values or an automatic proxy. Deletion of an imported version linked to a saved historical scenario is blocked until the scenario is removed.

The desktop **Historical data** tab imports a local CSV into an immutable SQLite version, selects its hash, and accepts a historical start date. Loan amount, term, annual-fraction margin (for example `0.02` for two percentage points), overpayments, and charges come from the **Simulation** form. Import, selection, backtest, and database operations use workers. After a successful backtest, the selected monthly values appear in a numeric table and the complete rate path replaces the form's rate fields; the result can be saved and reopened. A failed selection leaves the form intact and shows the missing or stale publication. The as-of cutoff is the local date when the run starts; future months, if any, use the core's explicitly labeled constant-future-rate scenario. The saved snapshot retains the CSV hash, classification, chosen observation/publication dates, monthly reset assumption, and result. PDF and XLSX show those details separately from the raw form JSON. Exact contract-specific 3M/6M resets, other bank product terms, and actual-day accrual remain outside this simplification.

Before a backtest replaces unsaved form values, the user confirms the replacement. Editing a CSV-backed rate or its date and index identity converts the complete form rate path to a hypothetical scenario: imported observation labels, publication dates, source names, the displayed observation table, and the CSV-version binding are removed. Changing loan amount or charges without changing the selected rate path retains the CSV binding and recalculates the assumption-based result. A saved CSV-backed scenario must match the selected observations, original rate-form values, and a core rerun from the retained bytes; opening it checks that the linked version still exists, has the recorded hash, and agrees with the saved rate-form state and selected CSV observations. Opening does not recalculate an older stored result with a possibly changed engine version. Late worker failures for superseded form inputs or rate-list refreshes do not replace current feedback.

## Primary-source review, 2026-11-29

| Candidate | Verified fact | Consequence before integration |
| --- | --- | --- |
| [GPW Benchmark WIBOR historical data](https://gpwbenchmark.pl/roczne) | GPW Benchmark identifies its own calculations from 2017-06-30, earlier ACI Polska data, and 2000–2005 Refinitiv data. The page prohibits other use of the Refinitiv data without prior written consent. | Separate the periods by provenance. Do not bundle, automatically ingest, or redistribute the restricted 2000–2005 series without verified rights. Public availability alone does not establish a general reuse license. |
| [GPW Benchmark POLSTR historical data](https://gpwbenchmark.pl/dane_historyczne) | POLSTR began publication on 2025-06-02 for the 2025-05-30 index date. Earlier administrator-calculated POLSTR and compounded-index values are explicitly preproduction history. | Preserve the preproduction classification; never present a 2003 POLSTR observation as historical fact. Check rights and exact index definition before an adapter. |
| [GPW Benchmark benchmark-use information](https://gpwbenchmark.pl/stosowanie_stawek_referencyjnych) | The administrator publishes benchmark-use contract material. | Review the applicable data-use terms and obtain the necessary rights before programmatic ingestion or distribution. |
| [NBP Web API](https://api.nbp.pl/) | The published API scope is exchange rates and gold prices. | Do not call it a policy-rate API. An NBP policy-rate provider needs a separately verified primary endpoint, format, and usage terms; an NBP policy rate is a distinct series, not WIBOR or POLSTR. |

This review establishes source constraints, not a legal permission to retrieve or repackage data. The approved local-data rules are in `harness/decision-log.md`; future external source access rights remain open. Tests use a clearly fictional `TEST INDEX` to exercise classifications and financial paths; no test value is a real-market observation or bundled reference data.
