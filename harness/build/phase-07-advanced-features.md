# Phase 7 — Advanced features and distribution

Status: **Scenario-template delivery gate passed for `f43fc28` ([run `49108253604`](https://github.com/NorbertSzala/LoanSim/actions/runs/49108253604)); final CI-evidence documentation gate pending; other candidates locked**. Source: `docs/source-requirements.md` §36.

## Objective, scope, and non-goals

The approved subset is user-created templates from saved scenarios. Selecting a template opens its entered inputs as a new editable draft; the user must explicitly calculate a new result. A normal saved-scenario duplicate already exists and is a distinct workflow. A template copied from a historical scenario retains its exact CSV-version link; deleting that version is blocked while the template exists. Refinancing, inflation-adjusted cost, present value, Monte Carlo rates, liquidity planning, saving-versus-overpaying, localization, installers, and release automation remain unapproved. Avoid treating exploratory simulation as a prediction.

## Dependencies and milestones

The template subset depends on the verified Phase 2 form and local history and Phase 6 CSV versioning. Milestones: (1) record approved behavior; (2) specify durable input copies, CSV linkage, and an editable-draft workflow; (3) write migration and GUI regression tests before implementation; (4) implement storage and worker-backed interface; (5) verify locally and, after separately authorized publication, inspect the exact-commit three-system hosted gate.

## Expected files and tests

The expected template files are `src/loansim/data/repository.py`, `src/loansim/gui/main_window.py`, `src/loansim/gui/history_view.py`, a template list view, presentation strings, database and offscreen GUI tests, and related documentation. Tests must cover migration, independent persistence after source scenario deletion, no reused result on application, unsaved-draft confirmation, stale worker responses, and CSV-version integrity and deletion guards. Distribution work would add platform-specific packaging and installation checks only after target platforms and license obligations are approved.

## Acceptance, risks, and owner questions

The template subset is locally acceptable when users can create, list, rename, delete, and apply their own templates offline; applying one leaves an editable unsaved draft with no current result or preview simulation and requires explicit calculation. The template payload stores only copied inputs and necessary CSV provenance, never the source result, schedule, historical result counts, or derived display state. The template name labels the list entry; the opened draft retains the source scenario's current saved name, color, and notes. Creation must reject a concurrent source change without writing a partial template and accept valid differently formatted snapshot JSON with its correct SHA-256. The original saved scenario and template remain independent. Historical templates retain their exact CSV-version link, and version deletion is blocked until every linked scenario and template is removed. Phase 7 cannot close without an exact delivered commit and a green Ubuntu, macOS, and Windows hosted gate, and other candidates require new owner authorization. Risks include stale results, corrupted stored inputs, misleading source attribution, and accidental replacement of unsaved form data.
