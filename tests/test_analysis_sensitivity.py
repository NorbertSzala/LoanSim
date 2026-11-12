"""Independent small-case checks for hypothetical fixed-rate sensitivity grids."""

from dataclasses import replace
from decimal import Decimal

from loansim.core.amortization import simulate
from loansim.core.models import OverpaymentPlan
from test_data_codec import sample_snapshot


def test_fixed_rate_and_regular_extra_grid_uses_core_cashflows() -> None:
    # Catches a heatmap that changes labels without resimulating each cell.
    from loansim.analysis.sensitivity import evaluate_sensitivity

    grid = evaluate_sensitivity(
        sample_snapshot(),
        rates=(Decimal("0"), Decimal("0.12")),
        monthly_extras=(Decimal("0.00"), Decimal("503.00")),
    )

    assert [(cell.interest, cell.financing_cost, cell.months) for cell in grid.cells[0]] == [
        (Decimal("0.00"), Decimal("0.00"), 2),
        (Decimal("0.00"), Decimal("0.00"), 1),
    ]
    assert [(cell.interest, cell.financing_cost, cell.months) for cell in grid.cells[1]] == [
        (Decimal("15.02"), Decimal("15.02"), 2),
        (Decimal("10.00"), Decimal("10.00"), 1),
    ]
    assert grid.assumption == "hypothetical fixed nominal annual rate"


def test_infeasible_grid_cell_keeps_reason_without_hiding_other_cells() -> None:
    # Catches a grid that aborts or fabricates zero for an impossible payment cap.
    from loansim.analysis.sensitivity import evaluate_sensitivity

    original = sample_snapshot()
    plan = OverpaymentPlan(monthly_cap=Decimal("510.00"))
    valid_result = simulate(original.terms, original.rate_plan, plan)
    base = replace(original, overpayments=plan, result=valid_result)

    grid = evaluate_sensitivity(
        base,
        rates=(Decimal("0.12"), Decimal("0.50")),
        monthly_extras=(Decimal("0.00"),),
    )

    assert grid.cells[0][0].reason is None
    assert grid.cells[1][0].interest is None
    assert grid.cells[1][0].financing_cost is None
    assert grid.cells[1][0].months is None
    assert grid.cells[1][0].reason is not None
    assert "cap" in grid.cells[1][0].reason


def test_numeric_overflow_marks_only_affected_cell_unavailable() -> None:
    from loansim.analysis.sensitivity import evaluate_sensitivity

    grid = evaluate_sensitivity(
        sample_snapshot(),
        rates=(Decimal("0.12"), Decimal("1e100000")),
        monthly_extras=(Decimal("0"),),
    )

    assert grid.cells[0][0].interest == Decimal("15.02")
    assert grid.cells[0][0].reason is None
    assert grid.cells[1][0].interest is None
    assert grid.cells[1][0].financing_cost is None
    assert grid.cells[1][0].months is None
    assert grid.cells[1][0].reason == "numeric range exceeded"
