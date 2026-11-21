"""Fixed/variable cost surfaces and honest sampled crossing intervals."""

from dataclasses import dataclass
from decimal import Decimal, DecimalException
from typing import Literal

from loansim.analysis.comparison import cost_mismatch_reasons, project_scenario
from loansim.analysis.stress import RateControl, evaluate_rate_stress
from loansim.core.models import require_decimal, require_money
from loansim.core.rates import FixedRate, PeriodicallyFixedRate, VariableRate
from loansim.data.repository import SavedScenario

Advantage = Literal["fixed", "variable", "equal"]


@dataclass(frozen=True, slots=True)
class BreakEvenCell:
    first_value: Decimal
    second_value: Decimal
    difference: Decimal | None
    advantage: Advantage | None
    reason: str | None
    near_equal: bool = False


@dataclass(frozen=True, slots=True)
class BreakEvenGrid:
    first_values: tuple[Decimal, ...]
    second_values: tuple[Decimal, ...]
    cells: tuple[tuple[BreakEvenCell, ...], ...]
    fixed_cost: Decimal
    assumption: str = "hypothetical user rate path; variable cost minus fixed cost"


def _axis(values: tuple[Decimal, ...], name: str) -> None:
    if not values:
        raise ValueError(f"{name} must contain at least one value")
    for value in values:
        require_decimal(value, name)
        if value < 0:
            raise ValueError(f"{name} rates must be nonnegative")
    if any(first >= second for first, second in zip(values, values[1:], strict=False)):
        raise ValueError(f"{name} must be strictly increasing")


def evaluate_break_even_grid(
    fixed: SavedScenario,
    variable: SavedScenario,
    *,
    controls: tuple[RateControl, ...],
    first_index: int,
    second_index: int,
    first_values: tuple[Decimal, ...],
    second_values: tuple[Decimal, ...],
    near_tolerance: Decimal | None = None,
) -> BreakEvenGrid:
    """Recalculate each two-control combination without claiming a unique root."""
    if not isinstance(
        fixed.snapshot.rate_plan, (FixedRate, PeriodicallyFixedRate)
    ) or not isinstance(variable.snapshot.rate_plan, VariableRate):
        raise ValueError("break-even needs fixed and variable rate scenarios")
    reasons = cost_mismatch_reasons(fixed, variable)
    if reasons:
        raise ValueError("incomparable baselines: " + ", ".join(reasons))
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
    if near_tolerance is not None:
        require_money(near_tolerance, "near_tolerance")
    if len(first_values) * len(second_values) > 225:
        raise ValueError("break-even grid exceeds 225 cells")
    fixed_cost = project_scenario(fixed).costs.financing_cost
    project_scenario(variable)
    rows = []
    for first_value in first_values:
        cells = []
        for second_value in second_values:
            changed = list(controls)
            changed[first_index] = RateControl(changed[first_index].period, first_value)
            changed[second_index] = RateControl(changed[second_index].period, second_value)
            try:
                stressed = evaluate_rate_stress(variable.snapshot, tuple(changed))
            except (ValueError, DecimalException) as error:
                cells.append(BreakEvenCell(first_value, second_value, None, None, str(error)))
            else:
                difference = stressed.stressed.financing_cost - fixed_cost
                advantage: Advantage = (
                    "fixed" if difference > 0 else "variable" if difference < 0 else "equal"
                )
                near_equal = (
                    near_tolerance is not None
                    and difference != 0
                    and abs(difference) <= near_tolerance
                )
                cells.append(
                    BreakEvenCell(
                        first_value, second_value, difference, advantage, None, near_equal
                    )
                )
        rows.append(tuple(cells))
    return BreakEvenGrid(first_values, second_values, tuple(rows), fixed_cost)


def slice_crossings(
    axis: tuple[Decimal, ...], differences: tuple[Decimal | None, ...]
) -> tuple[tuple[Decimal, Decimal], ...]:
    """Report every sampled equality or sign-change interval, without interpolation."""
    if len(axis) != len(differences):
        raise ValueError("slice axis and differences have different lengths")
    _axis(axis, "slice axis")
    crossings = []
    for index, (point, difference) in enumerate(zip(axis, differences, strict=True)):
        if difference is not None:
            require_decimal(difference, "cost difference")
        if difference == 0:
            crossings.append((point, point))
        if index == 0 or difference is None or difference == 0:
            continue
        previous = differences[index - 1]
        if (
            previous is not None
            and previous != 0
            and (previous < 0 < difference or previous > 0 > difference)
        ):
            crossings.append((axis[index - 1], point))
    return tuple(crossings)
