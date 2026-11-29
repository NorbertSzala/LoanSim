# Phase 4 risk and optimization closure

Source: `docs/source-requirements.md` §§12–15, 33; `harness/build/phase-04-risk-optimization.md`; approved choices in `harness/decision-log.md`.

The delivery commit is `82b3e205db3da0ef9337f0e06d785b66be9ee45a`. The final local pre-commit suite reported 283 passed, with Ruff lint and format, mypy, offline lock, and offline package build passing as recorded in `harness/build-log.md`. GitHub Actions [run `44958724858`](https://github.com/NorbertSzala/LoanSim/actions/runs/44958724858) completed successfully for the exact commit. Ubuntu, macOS, and Windows jobs all passed installation, import, tests, lint, format, type checking, and build. The Ubuntu-only Qt dependency step was skipped as intended on macOS and Windows.

The phase delivered saved-scenario cost ordering, separate household risk indicators, stress and sensitivity paths, fixed-versus-variable break-even, finite constrained search, and three-objective Pareto views under the recorded owner choices. The outputs expose assumptions, objective and constraint scope, and missing-value reasons. Native-window readability and Windows live-hook execution remain unverified. Phase 5 requires separate report choices and its own delivery gate.
