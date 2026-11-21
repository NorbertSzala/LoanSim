"""Two-control hypothetical rate grid for separate household risk indicators."""

from dataclasses import dataclass, replace
from decimal import Decimal, DecimalException

from loansim.analysis.risk import HouseholdInputs, RiskIndicator
from loansim.analysis.stress import RateControl, StressAdjustments, evaluate_stress
from loansim.core.models import require_decimal
from loansim.core.rates import FixedRate, PeriodicallyFixedRate
from loansim.data.codec import ScenarioSnapshot


@dataclass(frozen=True, slots=True)
class RiskSensitivityCell:
    first_value: Decimal
    second_value: Decimal
    maximum_mandatory: RiskIndicator
    maximum_income_ratio: RiskIndicator
    maximum_budget_excess: RiskIndicator
    minimum_reserve_months: RiskIndicator
    reason: str | None


@dataclass(frozen=True, slots=True)
class RiskSensitivityGrid:
    first_values: tuple[Decimal, ...]
    second_values: tuple[Decimal, ...]
    cells: tuple[tuple[RiskSensitivityCell, ...], ...]
    assumption: str = "hypothetical two-control step path; all risk indicators remain separate"


def _axis(values: tuple[Decimal, ...], name: str) -> None:
    if not values:
        raise ValueError(f"{name} must not be empty")
    for value in values:
        require_decimal(value, name)
        if value < 0:
            raise ValueError(f"{name} rates must be nonnegative")
    if any(first >= second for first, second in zip(values, values[1:], strict=False)):
        raise ValueError(f"{name} must be strictly increasing")


def evaluate_risk_sensitivity(
    snapshot: ScenarioSnapshot,
    household: HouseholdInputs,
    base_adjustments: StressAdjustments,
    *,
    controls: tuple[RateControl, ...],
    first_index: int,
    second_index: int,
    first_values: tuple[Decimal, ...],
    second_values: tuple[Decimal, ...],
) -> RiskSensitivityGrid:
    """Re-run each explicit rate pair through core and retain N/D reasons."""
    if isinstance(snapshot.rate_plan, FixedRate):
        raise ValueError("fully fixed rate has no shockable months")
    if isinstance(snapshot.rate_plan, PeriodicallyFixedRate) and (
        snapshot.rate_plan.fixed_months >= snapshot.terms.term_months
    ):
        raise ValueError("fixed protection covers the complete term")
    if (
        type(first_index) is not int
        or type(second_index) is not int
        or first_index == second_index
        or not 0 <= first_index < len(controls)
        or not 0 <= second_index < len(controls)
    ):
        raise ValueError("two different control indices are required")
    _axis(first_values, "first axis")
    _axis(second_values, "second axis")
    if len(first_values) * len(second_values) > 225:
        raise ValueError("risk grid exceeds 225 cells")
    rows = []
    for first_value in first_values:
        cells = []
        for second_value in second_values:
            changed = list(controls)
            changed[first_index] = RateControl(changed[first_index].period, first_value)
            changed[second_index] = RateControl(changed[second_index].period, second_value)
            try:
                outcome = evaluate_stress(
                    snapshot,
                    household,
                    replace(base_adjustments, rate_controls=tuple(changed)),
                )
            except (ValueError, DecimalException) as error:
                unavailable = RiskIndicator(None, None, str(error))
                cells.append(
                    RiskSensitivityCell(
                        first_value,
                        second_value,
                        unavailable,
                        unavailable,
                        unavailable,
                        unavailable,
                        str(error),
                    )
                )
            else:
                risk = outcome.risk
                cells.append(
                    RiskSensitivityCell(
                        first_value,
                        second_value,
                        risk.maximum_mandatory,
                        risk.maximum_income_ratio,
                        risk.maximum_budget_excess,
                        risk.minimum_reserve_months,
                        None,
                    )
                )
        rows.append(tuple(cells))
    return RiskSensitivityGrid(first_values, second_values, tuple(rows))
