"""Hand-checked hypothetical step paths and core stress comparisons."""

from datetime import date
from decimal import Decimal

import pytest

from loansim.core.amortization import simulate
from loansim.core.models import (
    Charge,
    ChargeCadence,
    ChargeCategory,
    ChargeFunding,
    ChargePayee,
    ExtraPayment,
    InstallmentType,
    LoanTerms,
    OverpaymentPlan,
)
from loansim.core.rates import (
    FixedRate,
    PeriodicallyFixedRate,
    RateObservation,
    VariableRate,
    rate_schedule,
)
from loansim.data.codec import ScenarioSnapshot


def test_control_points_hold_exact_monthly_values_without_interpolation() -> None:
    from loansim.analysis.stress import RateControl, expand_rate_controls

    rates = expand_rate_controls(
        (RateControl(1, Decimal("0.05")), RateControl(3, Decimal("0.09"))),
        first_period=1,
        last_period=4,
    )

    assert rates == (
        Decimal("0.05"),
        Decimal("0.05"),
        Decimal("0.09"),
        Decimal("0.09"),
    )


def test_periodic_fixed_protection_is_not_rewritten_by_stress_path() -> None:
    from loansim.analysis.stress import RateControl, build_hypothetical_plan

    original = PeriodicallyFixedRate(Decimal("0.04"), 2, FixedRate(Decimal("0.06")))
    stressed = build_hypothetical_plan(
        original,
        term_months=4,
        controls=(RateControl(3, Decimal("0.10")), RateControl(4, Decimal("0.12"))),
        as_of_date=date(2026, 12, 1),
    )

    assert tuple(row.nominal_annual for row in rate_schedule(stressed, 4, date(2027, 1, 1))) == (
        Decimal("0.04"),
        Decimal("0.04"),
        Decimal("0.10"),
        Decimal("0.12"),
    )


def test_stress_cost_difference_comes_from_core_cashflows() -> None:
    from loansim.analysis.stress import RateControl, evaluate_rate_stress

    terms = LoanTerms(Decimal("1000.00"), 1, date(2027, 1, 1), InstallmentType.ANNUITY)
    original = VariableRate(
        "manual index",
        Decimal("0.02"),
        (RateObservation(1, Decimal("0.10"), "hypothetical", "manual"),),
        date(2026, 12, 1),
    )
    extras = OverpaymentPlan()
    snapshot = ScenarioSnapshot(
        {}, {}, terms, original, extras, (), simulate(terms, original, extras)
    )

    stress = evaluate_rate_stress(snapshot, (RateControl(1, Decimal("0.24")),))

    assert stress.baseline.financing_cost == Decimal("10.00")
    assert stress.stressed.financing_cost == Decimal("20.00")
    assert stress.financing_cost_difference == Decimal("10.00")
    assert stress.maximum_mandatory_burden_difference == Decimal("10.00")
    assert stress.stressed.rows[0].rate_source_kind == "hypothetical"


def test_rate_stress_delta_uses_maximum_burden_with_due_mandatory_charge() -> None:
    from loansim.analysis.stress import RateControl, evaluate_rate_stress

    terms = LoanTerms(Decimal("1200.00"), 2, date(2027, 1, 1), InstallmentType.DECLINING)
    rate = VariableRate(
        "manual index",
        Decimal("0"),
        (
            RateObservation(1, Decimal("0.03"), "hypothetical", "manual"),
            RateObservation(2, Decimal("0.06"), "hypothetical", "manual"),
        ),
        date(2026, 12, 1),
    )
    charge = Charge(
        Decimal("10.00"),
        ChargeCategory.MANDATORY_CREDIT,
        ChargeCadence.MONTHLY,
        ChargeFunding.OWN_FUNDS,
        ChargePayee.LENDER,
        due_period=2,
    )
    extras = OverpaymentPlan()
    snapshot = ScenarioSnapshot(
        {}, {}, terms, rate, extras, (charge,), simulate(terms, rate, extras, charges=(charge,))
    )

    stress = evaluate_rate_stress(
        snapshot, (RateControl(1, Decimal("0.12")), RateControl(2, Decimal("0.06")))
    )

    # Baseline: max(603.00, 603.00 + 10.00) = 613.00.
    # Stress: max(612.00, 603.00 + 10.00) = 613.00.
    assert stress.maximum_mandatory_burden_difference == Decimal("0.00")
    assert stress.stressed.rows[0].mandatory_payment == Decimal("612.00")


def test_stress_rejects_missing_first_month_and_fully_fixed_plan() -> None:
    from loansim.analysis.stress import RateControl, build_hypothetical_plan

    original = FixedRate(Decimal("0.05"))
    with pytest.raises(ValueError, match="fixed"):
        build_hypothetical_plan(
            original,
            term_months=2,
            controls=(RateControl(1, Decimal("0.07")),),
            as_of_date=date(2026, 12, 1),
        )
    variable = VariableRate(
        "manual",
        Decimal("0"),
        (RateObservation(1, Decimal("0.05"), "hypothetical", "manual"),),
        date(2026, 12, 1),
    )
    with pytest.raises(ValueError, match="first"):
        build_hypothetical_plan(
            variable,
            term_months=2,
            controls=(RateControl(2, Decimal("0.07")),),
            as_of_date=date(2026, 12, 1),
        )


def test_combined_income_charge_and_reserve_stress_uses_core_rows() -> None:
    from loansim.analysis.risk import HouseholdInputs
    from loansim.analysis.stress import IncomeControl, StressAdjustments, evaluate_stress

    terms = LoanTerms(Decimal("1000.00"), 1, date(2027, 1, 1), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0"))
    extras = OverpaymentPlan()
    charge = Charge(
        Decimal("10.00"),
        ChargeCategory.MANDATORY_CREDIT,
        ChargeCadence.MONTHLY,
        ChargeFunding.OWN_FUNDS,
        ChargePayee.LENDER,
        due_period=1,
    )
    snapshot = ScenarioSnapshot(
        {}, {}, terms, rate, extras, (charge,), simulate(terms, rate, extras, charges=(charge,))
    )

    outcome = evaluate_stress(
        snapshot,
        HouseholdInputs(
            monthly_income=Decimal("2000.00"),
            fixed_expenses=Decimal("980.00"),
            liquid_reserves=Decimal("3000.00"),
        ),
        StressAdjustments(
            income_controls=(IncomeControl(1, Decimal("1000.00")),),
            recurring_charge_replacements=((0, Decimal("20.00")),),
            reserve_reduction=Decimal("1000.00"),
        ),
    )

    assert outcome.stressed.financing_cost == Decimal("20.00")
    assert outcome.financing_cost_difference == Decimal("10.00")
    assert outcome.risk.maximum_mandatory.value == Decimal("1020.00")
    assert outcome.maximum_mandatory_burden_difference == Decimal("10.00")
    assert outcome.risk.maximum_income_ratio.value == Decimal("1.02")
    assert outcome.risk.minimum_reserve_months.value == Decimal("1")
    assert outcome.income_path == (Decimal("1000.00"),)


def test_optional_charge_increase_does_not_raise_mandatory_burden_delta() -> None:
    from loansim.analysis.risk import HouseholdInputs
    from loansim.analysis.stress import StressAdjustments, evaluate_stress

    terms = LoanTerms(Decimal("1000.00"), 1, date(2027, 1, 1), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0"))
    charge = Charge(
        Decimal("20.00"),
        ChargeCategory.OPTIONAL_CREDIT,
        ChargeCadence.MONTHLY,
        ChargeFunding.OWN_FUNDS,
        ChargePayee.OTHER,
        due_period=1,
    )
    baseline = simulate(terms, rate, charges=(charge,))
    snapshot = ScenarioSnapshot({}, {}, terms, rate, OverpaymentPlan(), (charge,), baseline)

    outcome = evaluate_stress(
        snapshot,
        HouseholdInputs(monthly_income=Decimal("2000.00")),
        StressAdjustments(recurring_charge_replacements=((0, Decimal("30.00")),)),
    )

    assert outcome.risk.maximum_mandatory.value == Decimal("1000.00")
    assert outcome.maximum_mandatory_burden_difference == Decimal("0.00")
    assert outcome.financing_cost_difference == Decimal("10.00")
    assert outcome.risk.months[0].actual_outflow == Decimal("1030.00")


def test_optional_charge_can_indirectly_raise_burden_after_rate_reset() -> None:
    """Reference schedule: the total-outflow cap leaves 10 less extra principal."""
    from loansim.analysis.risk import HouseholdInputs
    from loansim.analysis.stress import StressAdjustments, evaluate_stress

    terms = LoanTerms(Decimal("1000.00"), 12, date(2027, 1, 1), InstallmentType.ANNUITY)
    rate = VariableRate(
        "manual",
        Decimal("0"),
        (
            RateObservation(1, Decimal("0.06"), "hypothetical", "manual"),
            RateObservation(2, Decimal("0.12"), "hypothetical", "manual"),
        ),
        date(2026, 12, 1),
    )
    optional = Charge(
        Decimal("20.00"),
        ChargeCategory.OPTIONAL_CREDIT,
        ChargeCadence.MONTHLY,
        ChargeFunding.OWN_FUNDS,
        ChargePayee.OTHER,
        due_period=1,
    )
    extras = OverpaymentPlan(monthly_cap=Decimal("200.00"))
    baseline = simulate(terms, rate, extras, charges=(optional,))
    snapshot = ScenarioSnapshot({}, {}, terms, rate, extras, (optional,), baseline)

    outcome = evaluate_stress(
        snapshot,
        HouseholdInputs(),
        StressAdjustments(recurring_charge_replacements=((0, Decimal("30.00")),)),
    )

    assert baseline.rows[0].mandatory_payment == Decimal("86.07")
    assert baseline.rows[0].applied_extra == Decimal("93.93")
    assert baseline.rows[0].closing_balance == Decimal("825.00")
    assert outcome.stressed.rows[0].applied_extra == Decimal("83.93")
    assert outcome.stressed.rows[0].closing_balance == Decimal("835.00")
    assert baseline.rows[1].mandatory_payment == Decimal("87.11")
    assert outcome.stressed.rows[1].mandatory_payment == Decimal("88.16")
    assert outcome.maximum_mandatory_burden_difference == Decimal("1.05")


def test_suspending_regular_extras_changes_interest_without_core_formula_change() -> None:
    from loansim.analysis.risk import HouseholdInputs
    from loansim.analysis.stress import StressAdjustments, evaluate_stress

    terms = LoanTerms(Decimal("1000.00"), 2, date(2027, 1, 1), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0.12"))
    extras = OverpaymentPlan(regular_amount=Decimal("100.00"))
    snapshot = ScenarioSnapshot({}, {}, terms, rate, extras, (), simulate(terms, rate, extras))

    outcome = evaluate_stress(
        snapshot, HouseholdInputs(), StressAdjustments(suspend_regular_extras=True)
    )

    assert outcome.stressed.total_interest == Decimal("15.02")
    assert outcome.financing_cost_difference == Decimal("1.00")
    assert outcome.stressed.rows[0].applied_extra == Decimal("0.00")


def test_suspending_regular_extras_also_disables_cap_generated_extra() -> None:
    from loansim.analysis.risk import HouseholdInputs
    from loansim.analysis.stress import StressAdjustments, evaluate_stress

    terms = LoanTerms(Decimal("1000.00"), 2, date(2027, 1, 1), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0.12"))
    extras = OverpaymentPlan(
        regular_amount=Decimal("100.00"),
        monthly_cap=Decimal("600.00"),
    )
    snapshot = ScenarioSnapshot({}, {}, terms, rate, extras, (), simulate(terms, rate, extras))

    outcome = evaluate_stress(
        snapshot, HouseholdInputs(), StressAdjustments(suspend_regular_extras=True)
    )

    # Baseline: first payment 507.51 + 92.49 extra, then 4.10 interest.
    # Removing both recurring extra mechanisms leaves the original two payments.
    assert snapshot.result.total_interest == Decimal("14.10")
    assert outcome.stressed.rows[0].mandatory_payment == Decimal("507.51")
    assert outcome.stressed.rows[0].applied_extra == Decimal("0.00")
    assert outcome.stressed.rows[0].closing_balance == Decimal("502.49")
    assert outcome.stressed.rows[1].interest == Decimal("5.02")
    assert outcome.stressed.total_interest == Decimal("15.02")
    assert outcome.financing_cost_difference == Decimal("0.92")

    with_one_time = OverpaymentPlan(
        regular_amount=Decimal("100.00"),
        one_time=(ExtraPayment(1, Decimal("20.00")),),
        monthly_cap=Decimal("600.00"),
    )
    one_time_snapshot = ScenarioSnapshot(
        {}, {}, terms, rate, with_one_time, (), simulate(terms, rate, with_one_time)
    )
    retained = evaluate_stress(
        one_time_snapshot, HouseholdInputs(), StressAdjustments(suspend_regular_extras=True)
    )
    assert retained.stressed.rows[0].applied_extra == Decimal("20.00")
    assert retained.stressed.rows[1].interest == Decimal("4.82")


def test_income_stress_step_path_updates_worst_month() -> None:
    from loansim.analysis.risk import HouseholdInputs
    from loansim.analysis.stress import IncomeControl, StressAdjustments, evaluate_stress

    terms = LoanTerms(Decimal("1000.00"), 2, date(2027, 1, 1), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0"))
    extras = OverpaymentPlan()
    snapshot = ScenarioSnapshot({}, {}, terms, rate, extras, (), simulate(terms, rate, extras))
    outcome = evaluate_stress(
        snapshot,
        HouseholdInputs(monthly_income=Decimal("2000.00")),
        StressAdjustments(
            income_controls=(
                IncomeControl(1, Decimal("2000.00")),
                IncomeControl(2, Decimal("1000.00")),
            )
        ),
    )

    assert outcome.income_path == (Decimal("2000.00"), Decimal("1000.00"))
    assert outcome.risk.maximum_income_ratio.value == Decimal("0.5")
    assert outcome.risk.maximum_income_ratio.period == 2
