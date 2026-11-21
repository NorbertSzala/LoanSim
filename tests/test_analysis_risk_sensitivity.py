"""Hand-derived risk grid values and infeasible cap cells."""

from dataclasses import replace
from decimal import Decimal

from loansim.analysis.risk import HouseholdInputs
from loansim.analysis.stress import RateControl, StressAdjustments
from loansim.core.amortization import simulate
from loansim.core.models import OverpaymentPlan
from test_analysis_break_even import _pair


def test_risk_grid_keeps_indicators_separate_and_reports_missing_income() -> None:
    from loansim.analysis.risk_sensitivity import evaluate_risk_sensitivity

    _fixed, variable = _pair()
    grid = evaluate_risk_sensitivity(
        variable.snapshot,
        HouseholdInputs(monthly_income=Decimal("1000.00")),
        StressAdjustments(),
        controls=(RateControl(1, Decimal("0.03")), RateControl(2, Decimal("0.06"))),
        first_index=0,
        second_index=1,
        first_values=(Decimal("0.03"), Decimal("0.06")),
        second_values=(Decimal("0.06"), Decimal("0.12")),
    )

    assert [[cell.maximum_mandatory.value for cell in row] for row in grid.cells] == [
        [Decimal("603.00"), Decimal("606.00")],
        [Decimal("606.00"), Decimal("606.00")],
    ]
    assert grid.cells[0][0].maximum_income_ratio.value == Decimal("0.603")
    assert grid.cells[1][1].maximum_income_ratio.value == Decimal("0.606")
    assert grid.cells[0][0].maximum_budget_excess.value is None


def test_risk_grid_preserves_missing_household_reason() -> None:
    from loansim.analysis.risk_sensitivity import evaluate_risk_sensitivity

    _fixed, variable = _pair()
    grid = evaluate_risk_sensitivity(
        variable.snapshot,
        HouseholdInputs(),
        StressAdjustments(),
        controls=(RateControl(1, Decimal("0.03")), RateControl(2, Decimal("0.06"))),
        first_index=0,
        second_index=1,
        first_values=(Decimal("0.03"),),
        second_values=(Decimal("0.06"),),
    )

    missing = grid.cells[0][0].maximum_income_ratio
    assert missing.value is None
    assert missing.reason == "income_ratio is unavailable from household inputs"


def test_risk_grid_marks_infeasible_rate_cap_combination() -> None:
    from loansim.analysis.risk_sensitivity import evaluate_risk_sensitivity

    _fixed, variable = _pair()
    capped = OverpaymentPlan(monthly_cap=Decimal("604.00"))
    snapshot = replace(
        variable.snapshot,
        overpayments=capped,
        result=simulate(variable.snapshot.terms, variable.snapshot.rate_plan, capped),
    )
    grid = evaluate_risk_sensitivity(
        snapshot,
        HouseholdInputs(),
        StressAdjustments(),
        controls=(RateControl(1, Decimal("0.03")), RateControl(2, Decimal("0.06"))),
        first_index=0,
        second_index=1,
        first_values=(Decimal("0.03"), Decimal("0.06")),
        second_values=(Decimal("0.06"),),
    )

    assert grid.cells[0][0].maximum_mandatory.value == Decimal("603.00")
    assert grid.cells[1][0].reason is not None
    assert "cap" in grid.cells[1][0].reason
