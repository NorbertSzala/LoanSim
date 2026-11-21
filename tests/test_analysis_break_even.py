"""Hand-calculated fixed/variable cost surface and crossing intervals."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from loansim.analysis.stress import RateControl
from loansim.core.amortization import simulate
from loansim.core.models import InstallmentType, LoanTerms, OverpaymentPlan
from loansim.core.rates import FixedRate, RateObservation, VariableRate
from loansim.data.codec import ScenarioSnapshot
from loansim.data.repository import SavedScenario


def _pair() -> tuple[SavedScenario, SavedScenario]:
    terms = LoanTerms(Decimal("1200.00"), 2, date(2027, 1, 1), InstallmentType.DECLINING)
    extras = OverpaymentPlan()
    fixed_rate = FixedRate(Decimal("0.06"))
    variable_rate = VariableRate(
        "manual",
        Decimal("0"),
        (
            RateObservation(1, Decimal("0.03"), "hypothetical", "manual"),
            RateObservation(2, Decimal("0.06"), "hypothetical", "manual"),
        ),
        date(2026, 12, 1),
    )
    fixed_snapshot = ScenarioSnapshot(
        {}, {}, terms, fixed_rate, extras, (), simulate(terms, fixed_rate, extras)
    )
    variable_snapshot = ScenarioSnapshot(
        {}, {}, terms, variable_rate, extras, (), simulate(terms, variable_rate, extras)
    )
    return (
        SavedScenario("fixed", "Fixed", "#112233", "", "", "", "0.1.0", fixed_snapshot),
        SavedScenario("variable", "Variable", "#112233", "", "", "", "0.1.0", variable_snapshot),
    )


def test_two_parameter_grid_reconciles_cost_difference_and_advantage() -> None:
    from loansim.analysis.break_even import evaluate_break_even_grid

    fixed, variable = _pair()
    grid = evaluate_break_even_grid(
        fixed,
        variable,
        controls=(RateControl(1, Decimal("0.03")), RateControl(2, Decimal("0.06"))),
        first_index=0,
        second_index=1,
        first_values=(Decimal("0.03"), Decimal("0.06")),
        second_values=(Decimal("0.06"), Decimal("0.12")),
    )

    assert fixed.snapshot.result.financing_cost == Decimal("9.00")
    assert [[cell.difference for cell in row] for row in grid.cells] == [
        [Decimal("-3.00"), Decimal("0.00")],
        [Decimal("0.00"), Decimal("3.00")],
    ]
    assert [[cell.advantage for cell in row] for row in grid.cells] == [
        ["variable", "equal"],
        ["equal", "fixed"],
    ]


def test_slice_reports_all_sign_change_intervals_or_none() -> None:
    from loansim.analysis.break_even import slice_crossings

    axis = (Decimal("1"), Decimal("2"), Decimal("3"), Decimal("4"))
    assert slice_crossings(axis, (Decimal("-2"), Decimal("1"), Decimal("-1"), Decimal("2"))) == (
        (Decimal("1"), Decimal("2")),
        (Decimal("2"), Decimal("3")),
        (Decimal("3"), Decimal("4")),
    )
    assert slice_crossings(axis, (Decimal("1"), Decimal("2"), Decimal("3"), Decimal("4"))) == ()
    assert slice_crossings(
        (Decimal("1"), Decimal("2"), Decimal("3")),
        (Decimal("-1"), Decimal("0"), Decimal("1")),
    ) == ((Decimal("2"), Decimal("2")),)


def test_grid_rejects_different_principal_baselines() -> None:
    from dataclasses import replace

    from loansim.analysis.break_even import evaluate_break_even_grid

    fixed, variable = _pair()
    other_terms = replace(variable.snapshot.terms, purchase_loan=Decimal("1000.00"))
    other_snapshot = replace(
        variable.snapshot,
        terms=other_terms,
        result=simulate(other_terms, variable.snapshot.rate_plan, variable.snapshot.overpayments),
    )

    with pytest.raises(ValueError, match="incomparable"):
        evaluate_break_even_grid(
            fixed,
            replace(variable, snapshot=other_snapshot),
            controls=(RateControl(1, Decimal("0.03")), RateControl(2, Decimal("0.06"))),
            first_index=0,
            second_index=1,
            first_values=(Decimal("0.03"),),
            second_values=(Decimal("0.06"),),
        )


def test_near_equality_needs_an_explicit_pln_tolerance() -> None:
    from loansim.analysis.break_even import evaluate_break_even_grid

    fixed, variable = _pair()
    controls = (RateControl(1, Decimal("0.059")), RateControl(2, Decimal("0.06")))
    exact_only = evaluate_break_even_grid(
        fixed,
        variable,
        controls=controls,
        first_index=0,
        second_index=1,
        first_values=(Decimal("0.059"),),
        second_values=(Decimal("0.06"),),
    )
    with_tolerance = evaluate_break_even_grid(
        fixed,
        variable,
        controls=controls,
        first_index=0,
        second_index=1,
        first_values=(Decimal("0.059"),),
        second_values=(Decimal("0.06"),),
        near_tolerance=Decimal("0.10"),
    )

    assert exact_only.cells[0][0].difference == Decimal("-0.10")
    assert exact_only.cells[0][0].near_equal is False
    assert with_tolerance.cells[0][0].near_equal is True
    assert with_tolerance.cells[0][0].advantage == "variable"


def test_full_grid_reports_every_cent_equal_sample_on_slice() -> None:
    from loansim.analysis.break_even import evaluate_break_even_grid, slice_crossings

    fixed, variable = _pair()
    second_values = (Decimal("0.05998"), Decimal("0.06"), Decimal("0.06002"))
    grid = evaluate_break_even_grid(
        fixed,
        variable,
        controls=(RateControl(1, Decimal("0.06")), RateControl(2, Decimal("0.06"))),
        first_index=0,
        second_index=1,
        first_values=(Decimal("0.06"),),
        second_values=second_values,
    )

    # 1200.00 declining: first-month interest 6.00 and second-month interest
    # rounds to 3.00 for all three sampled rates under ROUND_HALF_UP.
    assert tuple(cell.difference for cell in grid.cells[0]) == (
        Decimal("0.00"),
        Decimal("0.00"),
        Decimal("0.00"),
    )
    assert slice_crossings(
        grid.second_values, tuple(cell.difference for cell in grid.cells[0])
    ) == (
        (Decimal("0.05998"), Decimal("0.05998")),
        (Decimal("0.06"), Decimal("0.06")),
        (Decimal("0.06002"), Decimal("0.06002")),
    )


def test_full_grid_keeps_infeasible_cell_unavailable_with_reason() -> None:
    from loansim.analysis.break_even import evaluate_break_even_grid, slice_crossings

    fixed, variable = _pair()
    cap = OverpaymentPlan(monthly_cap=Decimal("606.00"))
    fixed_snapshot = replace(
        fixed.snapshot,
        overpayments=cap,
        result=simulate(fixed.snapshot.terms, fixed.snapshot.rate_plan, cap),
    )
    variable_snapshot = replace(
        variable.snapshot,
        overpayments=cap,
        result=simulate(variable.snapshot.terms, variable.snapshot.rate_plan, cap),
    )
    grid = evaluate_break_even_grid(
        replace(fixed, snapshot=fixed_snapshot),
        replace(variable, snapshot=variable_snapshot),
        controls=(RateControl(1, Decimal("0.03")), RateControl(2, Decimal("0.06"))),
        first_index=0,
        second_index=1,
        first_values=(Decimal("0.03"), Decimal("0.12")),
        second_values=(Decimal("0.06"),),
    )

    assert grid.cells[0][0].difference == Decimal("-3.01")
    assert grid.cells[1][0].difference is None
    assert grid.cells[1][0].reason is not None
    assert "cap" in grid.cells[1][0].reason
    assert slice_crossings(grid.first_values, tuple(row[0].difference for row in grid.cells)) == ()
