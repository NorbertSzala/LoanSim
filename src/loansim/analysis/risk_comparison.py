"""Side-by-side household indicators without a combined safety score."""

from dataclasses import dataclass
from decimal import Decimal

from loansim.analysis.comparison import cost_mismatch_reasons
from loansim.analysis.risk import HouseholdInputs, RiskSummary, evaluate_risk
from loansim.data.repository import SavedScenario

RISK_METRICS = (
    "maximum_mandatory",
    "maximum_income_ratio",
    "maximum_budget_excess",
    "minimum_reserve_months",
)


@dataclass(frozen=True, slots=True)
class RiskComparison:
    scenario_ids: tuple[str, ...]
    summaries: tuple[RiskSummary, ...]
    best_ids: dict[str, tuple[str, ...]]
    mismatch_reasons: tuple[str, ...]
    conflicting: bool


def compare_risk(
    scenarios: tuple[SavedScenario, ...], household: HouseholdInputs
) -> RiskComparison:
    """Mark each favorable indicator separately for comparable saved baselines."""
    if len(scenarios) < 2 or len({item.id for item in scenarios}) != len(scenarios):
        raise ValueError("risk comparison needs at least two distinct scenarios")
    reasons = tuple(
        dict.fromkeys(
            reason
            for scenario in scenarios[1:]
            for reason in cost_mismatch_reasons(scenarios[0], scenario)
        )
    )
    summaries = tuple(evaluate_risk(item.snapshot.result, household) for item in scenarios)
    best_ids: dict[str, tuple[str, ...]] = {}
    for metric in RISK_METRICS:
        values: tuple[Decimal | None, ...] = tuple(
            getattr(summary, metric).value for summary in summaries
        )
        if reasons or any(value is None for value in values):
            best_ids[metric] = ()
            continue
        available = tuple(value for value in values if value is not None)
        best = max(available) if metric == "minimum_reserve_months" else min(available)
        best_ids[metric] = tuple(
            item.id for item, value in zip(scenarios, values, strict=True) if value == best
        )
    winner_sets = {frozenset(ids) for ids in best_ids.values() if ids}
    return RiskComparison(
        tuple(item.id for item in scenarios),
        summaries,
        best_ids,
        reasons,
        len(winner_sets) > 1,
    )
