"""Series and cost projections reconciled against independent small cases."""

from dataclasses import replace
from datetime import date
from decimal import Decimal, localcontext

import pytest

from loansim.core.amortization import simulate
from loansim.core.models import (
    Charge,
    ChargeCadence,
    ChargeCategory,
    ChargeFunding,
    ChargePayee,
    InstallmentType,
    LoanTerms,
    OverpaymentPlan,
)
from loansim.core.rates import FixedRate, RateObservation, VariableRate
from loansim.data.codec import ScenarioSnapshot
from loansim.data.repository import SavedScenario


def _saved() -> SavedScenario:
    terms = LoanTerms(Decimal("1000.00"), 1, date(2026, 1, 1), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0.12"))
    plan = OverpaymentPlan()
    charges = (
        Charge(
            Decimal("100.00"),
            ChargeCategory.MANDATORY_CREDIT,
            ChargeCadence.ONCE,
            ChargeFunding.FINANCED,
            ChargePayee.LENDER,
        ),
        Charge(
            Decimal("10.00"),
            ChargeCategory.OPTIONAL_CREDIT,
            ChargeCadence.MONTHLY,
            ChargeFunding.OWN_FUNDS,
            ChargePayee.OTHER,
            due_period=1,
        ),
    )
    snapshot = ScenarioSnapshot(
        {}, {}, terms, rate, plan, charges, simulate(terms, rate, plan, charges=charges)
    )
    return SavedScenario("id-1", "Example", "#112233", "", "", "", "0.1.0", snapshot)


def test_projection_uses_saved_cashflows_and_reconciles_cost_waterfall() -> None:
    # Catches omission of funded origination charges or double-counting cash.
    from loansim.analysis.comparison import project_scenario

    projection = project_scenario(_saved())

    assert projection.name == "Example"
    assert projection.costs.interest == Decimal("11.00")
    assert projection.costs.mandatory_charges == Decimal("100.00")
    assert projection.costs.optional_charges == Decimal("10.00")
    assert projection.costs.financing_cost == Decimal("121.00")
    assert [point.balance for point in projection.points] == [Decimal("1100.00"), Decimal("0.00")]
    assert [point.mandatory_payment for point in projection.points] == [
        Decimal("0.00"),
        Decimal("1111.00"),
    ]
    assert [point.actual_cash_outflow for point in projection.points] == [
        Decimal("0.00"),
        Decimal("1121.00"),
    ]
    assert [point.cumulative_interest for point in projection.points] == [
        Decimal("0.00"),
        Decimal("11.00"),
    ]
    assert [point.cumulative_financing_cost for point in projection.points] == [
        Decimal("100.00"),
        Decimal("121.00"),
    ]
    assert [point.remaining_months for point in projection.points] == [1, 0]


def test_projection_rejects_internally_inconsistent_saved_total() -> None:
    # Catches a display that silently diverges from a saved result total.
    from loansim.analysis.comparison import project_scenario

    saved = _saved()
    bad_result = replace(saved.snapshot.result, total_interest=Decimal("12.00"))
    bad = replace(saved, snapshot=replace(saved.snapshot, result=bad_result))

    with pytest.raises(ValueError, match="reconcile"):
        project_scenario(bad)


def test_projection_rejects_cash_total_that_disagrees_with_rows_and_origination() -> None:
    # Catches a monthly cash series presented beside a conflicting saved summary.
    from loansim.analysis.comparison import project_scenario

    saved = _saved()
    bad_result = replace(saved.snapshot.result, total_cash_outflow=Decimal("1122.00"))
    bad = replace(saved, snapshot=replace(saved.snapshot, result=bad_result))

    with pytest.raises(ValueError, match="reconcile"):
        project_scenario(bad)


def test_actual_cash_series_includes_own_funds_charge_at_origination() -> None:
    # Catches a plotted cash series whose sum understates the core cash total.
    from loansim.analysis.comparison import project_scenario

    terms = LoanTerms(Decimal("1000.00"), 1, date(2026, 1, 1), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0"))
    plan = OverpaymentPlan()
    charge = Charge(
        Decimal("20.00"),
        ChargeCategory.MANDATORY_CREDIT,
        ChargeCadence.ONCE,
        ChargeFunding.OWN_FUNDS,
        ChargePayee.LENDER,
    )
    snapshot = ScenarioSnapshot(
        {}, {}, terms, rate, plan, (charge,), simulate(terms, rate, plan, charges=(charge,))
    )
    saved = replace(_saved(), snapshot=snapshot)

    points = project_scenario(saved).points

    assert [point.actual_cash_outflow for point in points] == [
        Decimal("20.00"),
        Decimal("1000.00"),
    ]
    assert sum((point.actual_cash_outflow for point in points), Decimal("0.00")) == Decimal(
        "1020.00"
    )


def test_projection_retains_future_rate_source_per_period() -> None:
    # Catches a chart that presents carried-forward future rates as observations.
    from loansim.analysis.comparison import project_scenario

    terms = LoanTerms(Decimal("1000.00"), 2, date(2027, 1, 1), InstallmentType.ANNUITY)
    rate = VariableRate(
        "Example index",
        Decimal("0.02"),
        (RateObservation(1, Decimal("0.05"), "hypothetical", "user path"),),
        date(2026, 12, 1),
    )
    plan = OverpaymentPlan()
    snapshot = ScenarioSnapshot({}, {}, terms, rate, plan, (), simulate(terms, rate, plan))
    saved = replace(_saved(), snapshot=snapshot)

    points = project_scenario(saved).points

    assert [point.rate_source_kind for point in points] == [
        None,
        "hypothetical",
        "constant_future",
    ]
    assert [point.rate_source_name for point in points] == [None, "user path", "user path"]


def test_assumption_differences_reports_changed_inputs_without_ranking() -> None:
    # Catches a comparison that hides differing loan size and timing.
    from loansim.analysis.comparison import assumption_differences

    first = _saved()
    second_terms = replace(
        first.snapshot.terms,
        purchase_loan=Decimal("2000.00"),
        start_date=date(2027, 1, 1),
    )
    second_result = simulate(
        second_terms,
        first.snapshot.rate_plan,
        first.snapshot.overpayments,
        charges=first.snapshot.charges,
    )
    second = replace(
        first,
        id="id-2",
        snapshot=replace(first.snapshot, terms=second_terms, result=second_result),
    )

    assert assumption_differences((first, second)) == ("purchase_loan", "start_date")
    assert assumption_differences((first,)) == ()


def test_financing_cost_difference_requires_shared_baseline() -> None:
    # Catches a numeric delta that conflates a changed loan amount with a rate change.
    from loansim.analysis.comparison import cost_mismatch_reasons, financing_cost_difference

    reference = _saved()
    rate = FixedRate(Decimal("0"))
    result = simulate(
        reference.snapshot.terms,
        rate,
        reference.snapshot.overpayments,
        charges=reference.snapshot.charges,
    )
    candidate = replace(
        reference,
        id="id-2",
        snapshot=replace(reference.snapshot, rate_plan=rate, result=result),
    )
    assert cost_mismatch_reasons(reference, candidate) == ()
    assert financing_cost_difference(reference, candidate) == Decimal("-11.00")

    larger = replace(candidate.snapshot.terms, purchase_loan=Decimal("2000.00"))
    larger_result = simulate(
        larger, rate, candidate.snapshot.overpayments, charges=candidate.snapshot.charges
    )
    unequal = replace(
        candidate, snapshot=replace(candidate.snapshot, terms=larger, result=larger_result)
    )
    assert cost_mismatch_reasons(reference, unequal) == ("purchase_loan",)
    assert financing_cost_difference(reference, unequal) is None


def test_cost_comparability_rejects_changed_start_fees_and_engine() -> None:
    # Catches a delta shown across different dates, fees, or calculation versions.
    from loansim.analysis.comparison import cost_mismatch_reasons

    reference = _saved()
    later = replace(reference.snapshot.terms, start_date=date(2027, 1, 1))
    later_result = simulate(
        later,
        reference.snapshot.rate_plan,
        reference.snapshot.overpayments,
        charges=(),
    )
    changed = replace(
        reference,
        engine_version="0.0.9",
        snapshot=replace(reference.snapshot, terms=later, charges=(), result=later_result),
    )
    assert cost_mismatch_reasons(reference, changed) == (
        "start_date",
        "charges",
        "engine_version",
    )


def test_charge_order_does_not_block_identical_financing_costs() -> None:
    # The two classified charges have the same cash effects in either input order.
    from loansim.analysis.comparison import cost_mismatch_reasons, financing_cost_difference

    reference = _saved()
    reversed_charges = tuple(reversed(reference.snapshot.charges))
    candidate = replace(
        reference,
        id="id-2",
        snapshot=replace(
            reference.snapshot,
            charges=reversed_charges,
            result=simulate(
                reference.snapshot.terms,
                reference.snapshot.rate_plan,
                reference.snapshot.overpayments,
                charges=reversed_charges,
            ),
        ),
    )

    assert reference.snapshot.result.financing_cost == Decimal("121.00")
    assert candidate.snapshot.result.financing_cost == Decimal("121.00")
    assert cost_mismatch_reasons(reference, candidate) == ()
    assert financing_cost_difference(reference, candidate) == Decimal("0.00")


def test_charge_display_name_does_not_change_financial_comparability() -> None:
    # A fee label is presentation metadata; it has no cash-flow effect.
    from loansim.analysis.comparison import (
        assumption_differences,
        cost_mismatch_reasons,
        financing_cost_difference,
    )

    reference = _saved()
    renamed_charges = (
        replace(reference.snapshot.charges[0], name="Renamed fee"),
        *reference.snapshot.charges[1:],
    )
    candidate = replace(
        reference,
        id="id-2",
        snapshot=replace(
            reference.snapshot,
            charges=renamed_charges,
            result=simulate(
                reference.snapshot.terms,
                reference.snapshot.rate_plan,
                reference.snapshot.overpayments,
                charges=renamed_charges,
            ),
        ),
    )

    assert candidate.snapshot.result.financing_cost == Decimal("121.00")
    assert (
        candidate.snapshot.result.total_cash_outflow == reference.snapshot.result.total_cash_outflow
    )
    assert assumption_differences((reference, candidate)) == ()
    assert cost_mismatch_reasons(reference, candidate) == ()
    assert financing_cost_difference(reference, candidate) == Decimal("0.00")


def test_projection_uses_stable_precision_for_saved_money() -> None:
    # A valid 121 PLN total must not become an apparent reconciliation error.
    from loansim.analysis.comparison import project_scenario

    with localcontext() as context:
        context.prec = 3
        projection = project_scenario(_saved())

    assert projection.costs.financing_cost == Decimal("121.00")
    assert projection.points[-1].cumulative_financing_cost == Decimal("121.00")


def test_projection_uses_stable_exponent_range_for_saved_money() -> None:
    from loansim.analysis.comparison import project_scenario

    saved = _saved()
    with localcontext() as context:
        context.Emax = 2
        projection = project_scenario(saved)

    assert projection.costs.financing_cost == Decimal("121.00")


def test_cost_difference_uses_stable_precision() -> None:
    from loansim.analysis.comparison import financing_cost_difference

    reference = _saved()
    candidate = replace(
        reference,
        id="id-2",
        snapshot=replace(
            reference.snapshot,
            result=replace(reference.snapshot.result, financing_cost=Decimal("142.99")),
        ),
    )
    with localcontext() as context:
        context.prec = 3
        difference = financing_cost_difference(reference, candidate)

    assert difference == Decimal("21.99")
