"""Net borrowing cash-flow values under explicit annual effective assumptions."""

from collections import Counter
from dataclasses import dataclass
from decimal import MAX_EMAX, MIN_EMIN, ROUND_HALF_UP, Context, Decimal, localcontext

from loansim.core.models import ZERO, ChargeCadence, ChargeCategory, ChargeFunding
from loansim.data.codec import ScenarioSnapshot

_CONTEXT = Context(prec=50, rounding=ROUND_HALF_UP, Emin=MIN_EMIN, Emax=MAX_EMAX)
_MIN_RATE = Decimal("-0.99")
_MAX_RATE = Decimal("1.00")
_CREDIT_CATEGORIES = (ChargeCategory.MANDATORY_CREDIT, ChargeCategory.OPTIONAL_CREDIT)


@dataclass(frozen=True, slots=True)
class TimeValueRow:
    period: int
    credit_cash_outflow: Decimal
    inflation_adjusted_outflow: Decimal
    discounted_outflow: Decimal


@dataclass(frozen=True, slots=True)
class TimeValueResult:
    source_snapshot: ScenarioSnapshot
    inflation_annual: Decimal
    discount_annual: Decimal
    net_loan_proceeds: Decimal
    upfront_credit_outflow: Decimal
    nominal_financing_cost: Decimal
    inflation_adjusted_cost: Decimal
    present_value_cost: Decimal
    rows: tuple[TimeValueRow, ...]


def validate_annual_effective_rate(value: Decimal, label: str) -> None:
    """Reject non-Decimal and out-of-contract annual effective assumptions."""
    if type(value) is not Decimal or not value.is_finite():
        raise ValueError(f"{label} must be a finite Decimal annual effective rate")
    if not _MIN_RATE <= value <= _MAX_RATE:
        raise ValueError(f"{label} must be between -0.99 and 1.00 inclusive")


def _period_value(cash: Decimal, annual_rate: Decimal, period: int) -> Decimal:
    if annual_rate == ZERO:
        return cash
    return cash / ((Decimal(1) + annual_rate) ** (Decimal(period) / Decimal(12)))


def analyze_time_value(
    snapshot: ScenarioSnapshot,
    *,
    inflation_annual: Decimal,
    discount_annual: Decimal,
) -> TimeValueResult:
    """Value validated stored credit flows without rerunning the loan model."""
    validate_annual_effective_rate(inflation_annual, "inflation")
    validate_annual_effective_rate(discount_annual, "discount")
    if not isinstance(snapshot, ScenarioSnapshot):
        raise ValueError("time-value analysis needs a validated scenario snapshot")

    with localcontext(_CONTEXT):
        result = snapshot.result
        events = result.charge_events
        rows = result.rows
        if not rows or result.effective_months != len(rows):
            raise ValueError("saved scenario cash-flow periods do not reconcile")
        if tuple(row.period for row in rows) != tuple(range(1, len(rows) + 1)):
            raise ValueError("saved scenario cash-flow periods do not reconcile")
        expected_events = Counter(
            (period, charge)
            for charge in snapshot.charges
            for period in range(len(rows) + 1)
            if (
                (charge.cadence is ChargeCadence.ONCE and period == charge.due_period)
                or (
                    charge.cadence is ChargeCadence.MONTHLY
                    and period >= charge.due_period
                    and (charge.last_period is None or period <= charge.last_period)
                )
            )
        )
        if Counter((event.period, event.charge) for event in events) != expected_events:
            raise ValueError("saved scenario charge events do not reconcile")
        if any(
            event.period < 0
            or event.period > len(rows)
            or event.charge not in snapshot.charges
            or event.cash_outflow
            != (event.charge.amount if event.charge.funding is ChargeFunding.OWN_FUNDS else ZERO)
            for event in events
        ):
            raise ValueError("saved scenario charge events do not reconcile")
        financed_charges = sum(
            (
                charge.amount
                for charge in snapshot.charges
                if charge.funding is ChargeFunding.FINANCED
            ),
            ZERO,
        )
        if result.initial_debt != snapshot.terms.purchase_loan + financed_charges:
            raise ValueError("saved scenario initial debt does not reconcile")
        credit_charges = sum(
            (
                event.charge.amount
                for event in events
                if event.charge.category in _CREDIT_CATEGORIES
            ),
            ZERO,
        )
        if (
            result.total_interest != sum((row.interest for row in rows), ZERO)
            or result.total_financing_charges != credit_charges
            or result.financing_cost != result.total_interest + credit_charges
            or result.total_cash_outflow
            != sum((event.cash_outflow for event in events if event.period == 0), ZERO)
            + sum((row.actual_cash_outflow for row in rows), ZERO)
        ):
            raise ValueError("saved scenario cash-flow totals do not reconcile")

        financed_credit_charges = sum(
            (
                charge.amount
                for charge in snapshot.charges
                if charge.funding is ChargeFunding.FINANCED
                and charge.category in _CREDIT_CATEGORIES
            ),
            ZERO,
        )
        net_proceeds = result.initial_debt - financed_credit_charges
        upfront_credit = sum(
            (
                event.cash_outflow
                for event in events
                if event.period == 0 and event.charge.category in _CREDIT_CATEGORIES
            ),
            ZERO,
        )
        valued_rows = []
        for row in rows:
            period_events = (event for event in events if event.period == row.period)
            period_charges = tuple(period_events)
            if (
                row.actual_cash_outflow
                != row.mandatory_payment + row.applied_extra + row.charge_outflow
                or row.charge_outflow != sum((event.cash_outflow for event in period_charges), ZERO)
            ):
                raise ValueError("saved scenario payment cash flow does not reconcile")
            acquisition_cash = sum(
                (
                    event.cash_outflow
                    for event in period_charges
                    if event.charge.category is ChargeCategory.ACQUISITION
                ),
                ZERO,
            )
            credit_cash = row.actual_cash_outflow - acquisition_cash
            if credit_cash < ZERO:
                raise ValueError("saved scenario acquisition cash flow exceeds payment")
            valued_rows.append(
                TimeValueRow(
                    row.period,
                    credit_cash,
                    _period_value(credit_cash, inflation_annual, row.period),
                    _period_value(credit_cash, discount_annual, row.period),
                )
            )
        nominal = upfront_credit + sum((row.credit_cash_outflow for row in valued_rows), ZERO)
        nominal -= net_proceeds
        if nominal != result.financing_cost:
            raise ValueError("saved scenario financing cost does not reconcile")
        inflation_cost = (
            upfront_credit
            - net_proceeds
            + sum((row.inflation_adjusted_outflow for row in valued_rows), ZERO)
        )
        present_cost = (
            upfront_credit
            - net_proceeds
            + sum((row.discounted_outflow for row in valued_rows), ZERO)
        )
        return TimeValueResult(
            snapshot,
            inflation_annual,
            discount_annual,
            net_proceeds,
            upfront_credit,
            nominal,
            inflation_cost,
            present_cost,
            tuple(valued_rows),
        )
