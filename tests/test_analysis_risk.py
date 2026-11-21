"""Independent monthly household-risk references from real repayment rows."""

from datetime import date
from decimal import Decimal

import pytest

from loansim.core.amortization import SimulationResult, simulate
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
from loansim.core.rates import FixedRate


def _one_month_result() -> SimulationResult:
    terms = LoanTerms(Decimal("1000.00"), 1, date(2027, 1, 1), InstallmentType.ANNUITY)
    charges = (
        Charge(
            Decimal("10.00"),
            ChargeCategory.MANDATORY_CREDIT,
            ChargeCadence.MONTHLY,
            ChargeFunding.OWN_FUNDS,
            ChargePayee.LENDER,
            due_period=1,
        ),
        Charge(
            Decimal("20.00"),
            ChargeCategory.OPTIONAL_CREDIT,
            ChargeCadence.MONTHLY,
            ChargeFunding.OWN_FUNDS,
            ChargePayee.OTHER,
            due_period=1,
        ),
    )
    return simulate(terms, FixedRate(Decimal("0")), OverpaymentPlan(), charges=charges)


def test_monthly_risk_separates_mandatory_burden_from_actual_outflow() -> None:
    from loansim.analysis.risk import HouseholdInputs, evaluate_risk

    result = evaluate_risk(
        _one_month_result(),
        HouseholdInputs(
            monthly_income=Decimal("2000.00"),
            fixed_expenses=Decimal("490.00"),
            liquid_reserves=Decimal("3000.00"),
            monthly_loan_limit=Decimal("1020.00"),
        ),
        mandatory_charge_categories=frozenset({ChargeCategory.MANDATORY_CREDIT}),
    )

    assert result.maximum_mandatory.value == Decimal("1010.00")
    assert result.maximum_mandatory.period == 1
    assert result.maximum_income_ratio.value == Decimal("0.505")
    assert result.maximum_budget_excess.value == Decimal("10.00")
    assert result.minimum_reserve_months.value == Decimal("2")
    assert result.months[0].actual_outflow == Decimal("1030.00")


@pytest.mark.parametrize(
    "categories",
    [
        frozenset({ChargeCategory.MANDATORY_CREDIT, ChargeCategory.OPTIONAL_CREDIT}),
        frozenset(),
    ],
)
def test_optional_or_missing_mandatory_categories_cannot_relabel_risk(
    categories: frozenset[ChargeCategory],
) -> None:
    from loansim.analysis.risk import HouseholdInputs, evaluate_risk

    with pytest.raises(ValueError, match="only mandatory credit charges"):
        evaluate_risk(
            _one_month_result(),
            HouseholdInputs(monthly_income=Decimal("2000.00")),
            mandatory_charge_categories=categories,
        )


def test_approved_default_counts_only_mandatory_credit_charges() -> None:
    from loansim.analysis.risk import HouseholdInputs, evaluate_risk

    result = evaluate_risk(_one_month_result(), HouseholdInputs(monthly_income=Decimal("2000.00")))

    assert result.maximum_mandatory.value == Decimal("1010.00")
    assert result.maximum_income_ratio.value == Decimal("0.505")


def test_missing_household_inputs_produce_unavailable_indicators() -> None:
    from loansim.analysis.risk import HouseholdInputs, evaluate_risk

    result = evaluate_risk(
        _one_month_result(),
        HouseholdInputs(),
        mandatory_charge_categories=frozenset({ChargeCategory.MANDATORY_CREDIT}),
    )

    assert result.maximum_mandatory.value == Decimal("1010.00")
    assert result.maximum_income_ratio.value is None
    assert result.maximum_income_ratio.reason is not None
    assert result.maximum_budget_excess.value is None
    assert result.maximum_budget_excess.reason is not None
    assert result.minimum_reserve_months.value is None
    assert result.minimum_reserve_months.reason is not None


def test_income_path_overrides_static_income_with_explicit_month_value() -> None:
    from loansim.analysis.risk import HouseholdInputs, evaluate_risk

    result = evaluate_risk(
        _one_month_result(),
        HouseholdInputs(monthly_income=Decimal("1000.00")),
        income_by_period=(Decimal("2000.00"),),
    )

    assert result.maximum_income_ratio.value == Decimal("0.505")
    assert result.months[0].income == Decimal("2000.00")

    with pytest.raises(ValueError, match="income path"):
        evaluate_risk(
            _one_month_result(),
            HouseholdInputs(),
            income_by_period=(),
        )


def test_zero_income_month_makes_whole_income_ratio_summary_unavailable() -> None:
    from loansim.analysis.risk import HouseholdInputs, evaluate_risk

    terms = LoanTerms(Decimal("1000.00"), 2, date(2027, 1, 1), InstallmentType.ANNUITY)
    result = simulate(terms, FixedRate(Decimal("0")))
    risk = evaluate_risk(
        result,
        HouseholdInputs(monthly_income=Decimal("2000.00")),
        income_by_period=(Decimal("2000.00"), Decimal("0.00")),
    )

    assert [month.mandatory_with_charges for month in risk.months] == [
        Decimal("500.00"),
        Decimal("500.00"),
    ]
    assert risk.months[0].income_ratio == Decimal("0.25")
    assert risk.months[1].income_ratio is None
    assert risk.maximum_income_ratio.value is None
    assert risk.maximum_income_ratio.reason is not None
    assert "month 2" in risk.maximum_income_ratio.reason
