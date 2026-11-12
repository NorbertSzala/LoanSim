# Comparison, optimization, and risk requirements

Source: `source-requirements.md` sections 11–15. Phase 3 comparison and visualization were authorized on 2026-11-08 with the choices in `harness/decision-log.md`; Phase 4 risk and optimization remain locked.

## Comparison

Users can create, duplicate, name, color, group, edit, save, and compare scenarios. Named comparison sets retain selected IDs and order, the chosen metric and horizontal axis, and each series' visibility; reopening restores the displayed set name. Existing sets without view settings default to principal balance by loan month with every member visible. Comparable views include principal balance, mandatory installments, actual payments, cumulative interest and financing cost, remaining duration, and rate paths. Every view uses saved result rows and identifies hypothetical or carried-forward future rates. Phase 3 does not rank scenarios.

A direct financing-cost difference is shown only when purchase-loan amount, start date, currency, modeled charges, calculation convention, and engine version match. Charge display names do not affect this check because they do not change modeled cash flows; charge classification, amounts, timing, funding, and payee still do. Differing rates, installment types, terms, and overpayments are disclosed as the scenario choices being compared. When baseline conditions differ, the dashboard still shows each scenario and explains N/D for its direct cost difference. A deleted member of a saved comparison set remains visible as N/D with a reason instead of silently disappearing.

## Cost and safety criteria

Cheapest depends on an explicitly chosen objective: nominal interest, financing cost, present value, duration, initial cash, or required installment. Safety must use transparent indicators such as maximum mandatory payment, income ratio under stress, liquidity reserve, rate sensitivity, and budget breach. Conflicting safety criteria should be shown as trade-offs, not collapsed into an unexplained score.

## Optimization and analysis views

Phase 3 provides a financing-cost waterfall with interest, mandatory credit charges, and optional credit charges. It displays principal and acquisition charges separately. Its first sensitivity heatmap varies an explicitly hypothetical fixed annual nominal rate and regular monthly extra principal, preserving all other scenario inputs, including any payment cap and one-time extras. It runs each cell through the current core engine and shows total interest, financing cost, or effective payoff months. Infeasible cells are N/D with a reason, and the grid is bounded to 225 cells. Each new comparison selection starts with principal by loan month; a restored named set uses its saved settings, and an active comparison retains its controls when its scenarios refresh. The chart offers a calendar-date axis and other result metrics, and provides a numeric table, color and stable line pattern for each scenario. Chart values reconcile with the same calculation engine as numeric results.

Phase 4 will separately define explicit objectives, constraints, stress, break-even, risk metrics, Pareto views, and any recommendation language.

## Unresolved before implementation

The owner must choose default ranking and safety criteria, permissible forecast families, optimization search bounds, and whether any recommendation language is allowed before Phase 4. Stress examples in the source are scenarios, not forecasts. See `requirements-traceability.md` for phase and test mapping.
