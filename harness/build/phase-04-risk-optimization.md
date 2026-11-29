# Phase 4 — Risk and optimization

Status: **COMPLETE for `82b3e205db3da0ef9337f0e06d785b66be9ee45a`**. The owner-approved risk and optimization choices are recorded in `harness/decision-log.md`. Source: `docs/source-requirements.md` §§12–15, 33; `docs/risk-model.md`.

## Objective, scope, and non-goals

Provide transparent cheapest and safest criteria, stress tests, fixed/variable break-even, constrained optimization, sensitivity, and Pareto results. No guaranteed prediction, hidden score, or objective-free recommendation.

## Dependencies and milestones

Depends on validated scenarios and approved metric and hypothetical-path choices. Phase 3 met its local and exact-commit hosted CI criteria for `3a8b3ef`. Milestones: (1) objective, comparison, and risk definitions with reference cases; (2) stress and break-even analysis; (3) constrained search and Pareto; (4) disclosure and regression review. The owner approved comparable-baseline financing-cost ordering, separate safety indicators, explicit candidate lists capped at 1000, three-objective Pareto across varying down payments, a stepwise graphical path editor, two-control break-even slices, mandatory-charge classification, and the additional stress set. Later owner decisions make an entire income-ratio series N/D for any zero-income month, suspend cap-generated extras along with fixed monthly extras, and define the stress maximum delta as the change in mandatory burden including due mandatory credit charges. The corresponding pure analysis and worker-backed GUI views were delivered in `82b3e20` and passed the [exact-commit hosted three-system CI run](https://github.com/NorbertSzala/LoanSim/actions/runs/44958724858).

## Expected files and tests

`src/loansim/analysis/` contains pure risk, risk comparison, risk sensitivity, stress, break-even, and optimization modules. The tests cover hand-derived household ratios and reserves, zero-income N/D aggregation, conflicting safety indicators between saved scenarios, mandatory versus optional charge classification, mandatory-burden deltas, protected fixed periods, combined income/charge/reserve stress, suspended cap-generated extras with retained one-time extras, comparable cost ranking, ties and three-objective Pareto, financial effects of term, monthly extra, and rate type, all three explicit search limits and the 1000/1001 boundary, full-grid cent-equal samples and infeasible cells, and an infeasible risk-grid cell. GUI tests cover the graphical/monthly editor, risk and optimization workers, opening another saved scenario, stale-snapshot invalidation, delayed worker responses, a complete combined stress request-to-result flow, numeric tables, saved-scenario risk comparison, and break-even invalidation after a saved rate changes. The source's broad future examples remain bounded by the approved Phase 4 decision set; no new `core` convention or forecast is introduced.

## Acceptance, risks, and owner questions

The owner confirmed on 2026-11-19 that the maximum mandatory-burden delta uses a full core re-simulation. An increased optional charge may indirectly raise a later mandatory installment when it reduces cap-generated extra principal before a rate reset; the charge itself remains excluded from mandatory burden. A hand-derived 6% to 12% reset case documents and tests that distinction.

Acceptance requires named objectives and constraints, correct rankings and Pareto sets, explicit uncertainty, and passing independent cases. Offscreen GUI and complete local checks passed; the [hosted Ubuntu, macOS, and Windows run](https://github.com/NorbertSzala/LoanSim/actions/runs/44958724858) completed successfully for the exact Phase 4 delivery commit. Risks: apparently objective advice from arbitrary assumptions and dense tables on small screens. Approved choices are in `harness/decision-log.md`. No objective-free recommendation language has been approved or implemented. Native-window readability remains unverified.
