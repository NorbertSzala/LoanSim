"""Independent cash-flow references for the approved Phase 7 time-value view."""

from dataclasses import replace
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, localcontext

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
from loansim.core.rates import FixedRate
from loansim.data.codec import ScenarioSnapshot
from test_data_codec import sample_snapshot


def _cent(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def test_two_month_net_value_matches_closed_form_reference() -> None:
    from loansim.analysis.time_value import analyze_time_value

    outcome = analyze_time_value(
        sample_snapshot(),
        inflation_annual=Decimal("0"),
        discount_annual=Decimal("0.20"),
    )

    assert outcome.nominal_financing_cost == Decimal("15.02")
    assert _cent(outcome.inflation_adjusted_cost) == Decimal("15.02")
    # Independent reference: 507.51 * (q + 1) / q**2 - 1000, q = 1.2**(1/12).
    assert _cent(outcome.present_value_cost) == Decimal("-7.82")
    assert tuple(row.credit_cash_outflow for row in outcome.rows) == (
        Decimal("507.51"),
        Decimal("507.51"),
    )


def test_financed_and_own_funds_charges_match_geometric_reference() -> None:
    from loansim.analysis.time_value import analyze_time_value

    terms = LoanTerms(Decimal("1200.00"), 12, date(2026, 1, 1), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0"), "manual")
    charges = (
        Charge(
            Decimal("60.00"),
            ChargeCategory.MANDATORY_CREDIT,
            ChargeCadence.ONCE,
            ChargeFunding.FINANCED,
            ChargePayee.LENDER,
        ),
        Charge(
            Decimal("120.00"),
            ChargeCategory.OPTIONAL_CREDIT,
            ChargeCadence.ONCE,
            ChargeFunding.OWN_FUNDS,
            ChargePayee.OTHER,
            due_period=12,
        ),
        Charge(
            Decimal("50.00"),
            ChargeCategory.ACQUISITION,
            ChargeCadence.ONCE,
            ChargeFunding.OWN_FUNDS,
            ChargePayee.OTHER,
        ),
    )
    snapshot = ScenarioSnapshot(
        {},
        {},
        terms,
        rate,
        OverpaymentPlan(),
        charges,
        simulate(terms, rate, charges=charges),
    )

    outcome = analyze_time_value(
        snapshot,
        inflation_annual=Decimal("0.20"),
        discount_annual=Decimal("0"),
    )

    assert outcome.net_loan_proceeds == Decimal("1200.00")
    assert outcome.upfront_credit_outflow == Decimal("0.00")
    assert outcome.nominal_financing_cost == Decimal("180.00")
    assert _cent(outcome.present_value_cost) == Decimal("180.00")
    # Independent reference: 105*(1-1/1.2)/(q-1) + 120/1.2 - 1200.
    assert _cent(outcome.inflation_adjusted_cost) == Decimal("43.08")
    assert outcome.rows[0].credit_cash_outflow == Decimal("105.00")
    assert outcome.rows[-1].credit_cash_outflow == Decimal("225.00")


def test_missing_financed_acquisition_event_is_rejected() -> None:
    from loansim.analysis.time_value import analyze_time_value

    terms = LoanTerms(Decimal("1000.00"), 1, date(2026, 1, 1), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0"), "manual")
    charge = Charge(
        Decimal("20.00"),
        ChargeCategory.ACQUISITION,
        ChargeCadence.ONCE,
        ChargeFunding.FINANCED,
        ChargePayee.OTHER,
    )
    result = simulate(terms, rate, charges=(charge,))
    valid = ScenarioSnapshot({}, {}, terms, rate, OverpaymentPlan(), (charge,), result)
    assert analyze_time_value(
        valid, inflation_annual=Decimal("0"), discount_annual=Decimal("0")
    ).nominal_financing_cost == Decimal("0.00")

    missing_event = replace(valid, result=replace(result, charge_events=()))
    with pytest.raises(ValueError, match="charge events"):
        analyze_time_value(
            missing_event,
            inflation_annual=Decimal("0"),
            discount_annual=Decimal("0"),
        )


@pytest.mark.parametrize("rate", [Decimal("-0.99"), Decimal("1.00")])
def test_approved_rate_endpoints_are_finite(rate: Decimal) -> None:
    from loansim.analysis.time_value import analyze_time_value

    outcome = analyze_time_value(sample_snapshot(), inflation_annual=rate, discount_annual=rate)
    assert outcome.inflation_adjusted_cost.is_finite()
    assert outcome.present_value_cost == outcome.inflation_adjusted_cost


@pytest.mark.parametrize("rate", [Decimal("-1"), Decimal("1.01"), Decimal("NaN"), 0.1])
def test_unapproved_or_inexact_rate_is_rejected(rate: object) -> None:
    from loansim.analysis.time_value import analyze_time_value

    with pytest.raises(ValueError, match="inflation"):
        analyze_time_value(sample_snapshot(), inflation_annual=rate, discount_annual=Decimal(0))  # type: ignore[arg-type]


def test_caller_decimal_precision_cannot_change_time_value() -> None:
    from loansim.analysis.time_value import analyze_time_value

    snapshot = sample_snapshot()
    expected = analyze_time_value(
        snapshot, inflation_annual=Decimal("0.20"), discount_annual=Decimal("0.20")
    )
    with localcontext() as context:
        context.prec = 9
        actual = analyze_time_value(
            snapshot, inflation_annual=Decimal("0.20"), discount_annual=Decimal("0.20")
        )
    assert actual == expected
