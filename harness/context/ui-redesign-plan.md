# Existing desktop UI redesign plan

Authorization: the owner issued `ui-redesign-agent-prompt.md` on 2026-12-17 for local presentation and navigation work only. The owner selected grouped left navigation and an 800×600 native window target. `PROMPTS.md` was already locally modified before this task and is outside this plan.

## Boundaries

Keep the eleven existing destinations and their `QTabWidget` page identities so current cross-view signals, stale-worker guards, saved scenario bindings, and tests continue to address the same views. Do not change financial calculations, storage, providers, report values, or the meaning of any saved result. Show the first modeled mandatory payment as a first-month figure, never as a guaranteed payment for the full path. Keep the existing estimate and non-RRSO wording visible.

## Tasks

1. **Grouped navigation.** Create `src/loansim/gui/navigation.py` with a keyboard-operable, text-labeled tree covering all eleven destinations in four groups. Replace the visible tab bar in `main_window.py` with that navigation; synchronize programmatic page changes back to the selected tree item. At narrow widths, use a grouped menu so the 800×600 target remains usable. Preserve direct buttons from History, Results, Comparison, and Templates. Add `tests/test_gui_navigation.py` for mouse and keyboard routes, sync, form preservation, and the 800×600 target. Add Polish labels to `strings.py`.
2. **Results overview.** Refactor `results_view.py` to put first-month mandatory payment, modeled financing cost, repayment duration, and initial nominal rate before other totals. Present the estimate and rate-path caveat near them; show one balance chart. Put the complete numeric balance series behind a labeled chart tab in `chart.py`, and the detailed summary and schedule behind a labeled results section. Preserve widget fields, result updates, disabled exports on stale input, and cleared template drafts. Extend `tests/test_gui_chart.py`, `tests/test_gui_navigation.py`, and `tests/test_gui_small_window.py`.
3. **Worst-case and regression review.** Exercise long Polish names, large/small amounts, signed and N/D fields, empty and many saved records, long provenance, all navigation labels, enlarged fonts, and the smallest window in automated offscreen fixtures or temporary local review surfaces. Keep full names available through tooltips and explain empty lists in `history_view.py` and `template_view.py`; let Template actions wrap into two rows. Run targeted GUI tests after each change and the complete local suite plus Ruff, mypy, lock, and package build. Inspect native macOS when available, distinguishing it from offscreen and hosted evidence.
4. **Record evidence.** Update `docs/ui-specification.md`, `harness/build-log.md`, and `harness/status.md` with the resulting behavior, actual checks, and any platform limits. Record only the owner's actual navigation and size choices in `harness/decision-log.md`.

No Git staging, commit, push, or history-changing operation is part of this plan. A later exact-commit Ubuntu, macOS, and Windows hosted run is required for delivery closure after separately authorized publication.
