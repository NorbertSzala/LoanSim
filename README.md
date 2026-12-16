# LoanSim

LoanSim is an offline desktop project for transparent mortgage simulations, comparisons, risk analysis, and exports. Phase 1 provides an I/O-free approximate monthly mortgage engine. Phase 2 adds a single-scenario PySide6 form, results, a balance chart, and local SQLite history. Phase 3 adds comparison, cost and sensitivity views around saved results. Phase 4 adds risk, stress, break-even, and constrained search views. Phase 5 adds local PDF and XLSX reports. Phase 6 adds local CSV rate history and assumption-based backtesting. The approved Phase 7 scope adds user-created scenario templates and two net-borrowing-cash-flow time-value analyses.

## Current state

Phases 0–3 met their local criteria and exact-commit hosted Ubuntu, macOS, and Windows CI gates for commits `3642027` ([run `41320491886`](https://github.com/NorbertSzala/LoanSim/actions/runs/41320491886)), `07391f3` ([run `42482359059`](https://github.com/NorbertSzala/LoanSim/actions/runs/42482359059)), and `3a8b3ef` ([run `43710857587`](https://github.com/NorbertSzala/LoanSim/actions/runs/43710857587)), respectively. Phase 4 met the same gate for `82b3e20` ([run `44958724858`](https://github.com/NorbertSzala/LoanSim/actions/runs/44958724858)). Phase 5 met the same gate for `36619ae` ([run `46297150439`](https://github.com/NorbertSzala/LoanSim/actions/runs/46297150439)). Phase 6 met its approved local scope and the same gate for `46463b9` ([run `46320475957`](https://github.com/NorbertSzala/LoanSim/actions/runs/46320475957)). Phase 7 template delivery `f43fc28` and documentation follow-up `8dcc0966` each passed an exact-commit hosted Ubuntu, macOS, and Windows gate ([runs `49108253604`](https://github.com/NorbertSzala/LoanSim/actions/runs/49108253604) and [`49110739514`](https://github.com/NorbertSzala/LoanSim/actions/runs/49110739514)). The time-value feature commit `a325d9f44e8fcca63d548c7823430b78b0bf77e7` passed all required jobs in hosted [run `49877483716`, attempt 2](https://github.com/NorbertSzala/LoanSim/actions/runs/49877483716); the first Windows attempt hit its 20-minute job timeout, and the rerun passed. The final published documentation SHA `a661d091ed7977791f6371860727c2e4e4971fd1` passed the exact-SHA Ubuntu, macOS, and Windows gate in [run `49884664739`](https://github.com/NorbertSzala/LoanSim/actions/runs/49884664739), completing the approved Phase 7 scope. The local suite reported 429 tests passed; six other candidates are explicitly deferred. The currently trusted SessionStart hook has a stale phase reminder; `AGENTS.md` and `harness/status.md` record current authorization. Native-window and Windows live-hook inspection remain unverified.

## Start here in a new checkout

1. Read `AGENTS.md`, `harness/status.md`, and `harness/decision-log.md` to identify the current authorization and unresolved decisions.
2. Read `docs/source-requirements.md` for the original requirements, then `PLANS.md` and the relevant `harness/build/phase-*.md` for the requested phase. Planned later phases grant no implementation permission.
3. Inspect `git status --short` before editing; the status document is a handoff, while Git shows the current local changes.
4. For verification, use the commands below and compare the results with the relevant notes in `harness/context/`. Report checks you actually ran and any platform limits.

Repository instructions, plans, decisions, reviewed project skills, and the shared hook belong in Git. `VERIFY_PROGRESS_PROMPT.md`, imported third-party skills, environments, caches, and secrets remain local or ignored. A fresh checkout may not contain the optional audit prompt.

## Document map

- `docs/source-requirements.md`: original owner-provided product and workflow source; preserve unchanged.
- `VERIFY_PROGRESS_PROMPT.md`: optional owner-provided local checklist for independent, read-only audits; Git ignores it, so fresh checkouts may not contain it.
- `GOALS.md`: product intent and limitations.
- `PLANS.md`: phase roadmap and authorization state.
- `PROMPTS.md`: reusable prompts that retain owner control.
- `docs/requirements-traceability.md`: grouped source-to-phase register; unresolved details remain visible.
- `docs/repository-audit.md` and `docs/codex-migration.md`: baseline inventory and Claude-to-Codex assessment.
- `harness/status.md`, `harness/decision-log.md`, and `harness/build-log.md`: current permission, owner decisions, and observed work.

The source specification also describes external providers and advanced features. Local CSV handling is available in Phase 6; automatic external providers need verified access rights. Phase 7 has delivered user-created scenario templates and locally implemented net-cash-flow time-value analyses. Six other candidates are explicitly deferred. Installation and verification evidence is recorded in the phase plans and `harness/build-log.md`.

## Install and verify

Use Python 3.11 or newer and [uv](https://docs.astral.sh/uv/). Install the locked package and development tools with `uv sync --locked --python 3.11`. Run `uv run --locked pytest -q`, `uv run --locked ruff check .codex/hooks src tests`, `uv run --locked ruff format --check .codex/hooks src tests`, and `uv run --locked mypy .codex/hooks src/loansim tests`. Launch the desktop window with `uv run --locked python -m loansim` (or `uv run --locked loansim`). Its SQLite history is stored under the platform application-data directory; set `LOANSIM_DATA_DIR` to use a chosen local directory. Simulation, comparison, and sensitivity work offline. In History, select at least two saved scenarios and choose **Compare**; use the group filter, named-set controls, and sensitivity button for the other Phase 3 views. From a calculated result, open **Risk and stress** for household indicators, the rate-path editor, and risk sensitivity map, or **Search variants** for explicit finite optimization. The comparison dashboard also compares separate household risk indicators for selected saved scenarios. A saved fixed/variable comparison exposes **Compare cost under rate changes** for the two-parameter break-even grid. These Phase 4 results depend on the user's hypothetical assumptions and do not give a loan recommendation. On the Results screen, **Export PDF** and **Export XLSX** save the current valid calculation, including an unsaved result. The Comparison screen exports its complete selected saved set. Reports contain summaries, assumptions, complete monthly schedules, charts, and only still-current executed analyses. The save dialog asks before replacing an existing file.

For a local historical simulation, first enter the loan amount, term, margin as an annual fraction, charges, and overpayments on **Simulation**. Then use **Historical data** to import a CSV matching the exact [template](docs/data-sources.md), select its immutable hash-identified version and start date, and run the backtest. The selected monthly observations and their dates are displayed in a table; the result can be saved and exported. Imports are unverified user-declared sources, gaps older than 31 days fail, and future months use a labeled constant-rate scenario. Saved historical scenarios prevent deletion of their source version. The result models user assumptions and is not an actual historical mortgage offer.

To reuse your inputs, save a calculated scenario, select it in **History**, and choose **Create template**. The **Templates** tab uses the template name as its list label; opening one restores the current saved name, color, and notes of its source scenario in a new editable draft. Opening asks before replacing unsaved form changes and clears the previous result, schedule, chart, and saved-scenario identity. Form validation does not simulate the loan; press **Calculate** for a new result. A historical template retains the exact imported CSV version and necessary source provenance, while omitting prior result counts and derived display state. The CSV version cannot be deleted while the template exists. The delivery and documentation commits passed their separate exact-commit hosted three-system gates.

For time-value analysis, save a calculated scenario, select it in **History**, and choose **Time value**. Enter separate annual effective inflation and discount rates as fractions (`0.02` means 2%) within -99% to +100%, then run the analysis. The tab shows the signed net borrowing cost after inflation and the present value of the same cash flows, plus a period-by-period table. A negative rate or result has an explicit explanation. The two rates are assumptions, not forecasts; changing either clears the current result. The tab can export the bound saved scenario with this analysis in PDF or XLSX. The rates are not saved to history. See [the full cash-flow convention](docs/time-value-analysis.md).

## Phase 1 calculation example

The engine accepts explicit `Decimal` inputs and returns an auditable schedule. This example is an estimate under twelve equal model periods per year, nominal annual interest divided by twelve, and cent settlement with `ROUND_HALF_UP`:

```python
from datetime import date
from decimal import Decimal

from loansim.core.amortization import simulate
from loansim.core.models import InstallmentType, LoanTerms
from loansim.core.rates import FixedRate

terms = LoanTerms(Decimal("1000.00"), 2, date(2026, 1, 1), InstallmentType.ANNUITY)
result = simulate(terms, FixedRate(Decimal("0.12")))
assert result.total_interest == Decimal("15.02")
assert result.rows[-1].closing_balance == Decimal("0.00")
```

The schedule exposes rate provenance, charges, mandatory and extra principal, actual monthly cash outflow including recurring own-funds charges, remaining balance, and an explicit estimate notice. Its simplified effective annual interest rate is a monthly-compounding conversion and is **not official RRSO**. See `docs/financial-assumptions.md` and `docs/mathematical-model.md` for formulas and exclusions. Phase 1 rejects recurring charges marked as financed.
