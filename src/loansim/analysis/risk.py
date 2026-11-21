"""Transparent household indicators from core payment rows and explicit inputs."""

from dataclasses import dataclass
from decimal import Decimal

from loansim.core.amortization import SimulationResult
from loansim.core.models import ZERO, ChargeCategory, financial_precision, require_money


@dataclass(frozen=True, slots=True)
class HouseholdInputs:
    monthly_income: Decimal | None = None
    fixed_expenses: Decimal | None = None
    liquid_reserves: Decimal | None = None
    monthly_loan_limit: Decimal | None = None

    def __post_init__(self) -> None:
        for name in (
            "monthly_income",
            "fixed_expenses",
            "liquid_reserves",
            "monthly_loan_limit",
        ):
            amount = getattr(self, name)
            if amount is not None:
                require_money(amount, name)


@dataclass(frozen=True, slots=True)
class RiskMonth:
    period: int
    mandatory_with_charges: Decimal
    actual_outflow: Decimal
    income: Decimal | None
    income_ratio: Decimal | None
    budget_excess: Decimal | None
    reserve_months: Decimal | None


@dataclass(frozen=True, slots=True)
class RiskIndicator:
    value: Decimal | None
    period: int | None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class RiskSummary:
    months: tuple[RiskMonth, ...]
    maximum_mandatory: RiskIndicator
    maximum_income_ratio: RiskIndicator
    maximum_budget_excess: RiskIndicator
    minimum_reserve_months: RiskIndicator


APPROVED_MANDATORY_CATEGORIES = frozenset({ChargeCategory.MANDATORY_CREDIT})


def _extreme(months: tuple[RiskMonth, ...], field: str, *, minimum: bool = False) -> RiskIndicator:
    available = tuple(
        (getattr(month, field), month.period)
        for month in months
        if getattr(month, field) is not None
    )
    if not available:
        return RiskIndicator(None, None, f"{field} is unavailable from household inputs")
    selected = (min if minimum else max)(available, key=lambda item: item[0])
    return RiskIndicator(selected[0], selected[1])


@financial_precision
def evaluate_risk(
    result: SimulationResult,
    household: HouseholdInputs,
    *,
    mandatory_charge_categories: frozenset[ChargeCategory] = APPROVED_MANDATORY_CATEGORIES,
    income_by_period: tuple[Decimal, ...] | None = None,
) -> RiskSummary:
    """Compute separate period indicators without choosing a safety score."""
    if (
        not isinstance(mandatory_charge_categories, frozenset)
        or mandatory_charge_categories != APPROVED_MANDATORY_CATEGORIES
    ):
        raise ValueError("mandatory burden may include only mandatory credit charges")
    if not result.rows:
        raise ValueError("risk indicators need repayment rows")
    if income_by_period is not None:
        if not isinstance(income_by_period, tuple) or len(income_by_period) < len(result.rows):
            raise ValueError("income path must cover every modeled payment month")
        for path_value in income_by_period:
            require_money(path_value, "income path value")
    months = []
    for row in result.rows:
        selected_charges = sum(
            (
                event.cash_outflow
                for event in result.charge_events
                if event.period == row.period
                and event.charge.category in mandatory_charge_categories
            ),
            ZERO,
        )
        mandatory = row.mandatory_payment + selected_charges
        income = (
            household.monthly_income
            if income_by_period is None
            else income_by_period[row.period - 1]
        )
        income_ratio = mandatory / income if income is not None and income > ZERO else None
        budget_excess = (
            max(row.actual_cash_outflow - household.monthly_loan_limit, ZERO)
            if household.monthly_loan_limit is not None
            else None
        )
        reserve_months = (
            household.liquid_reserves / (household.fixed_expenses + mandatory)
            if household.liquid_reserves is not None
            and household.fixed_expenses is not None
            and household.fixed_expenses + mandatory > ZERO
            else None
        )
        months.append(
            RiskMonth(
                row.period,
                mandatory,
                row.actual_cash_outflow,
                income,
                income_ratio,
                budget_excess,
                reserve_months,
            )
        )
    series = tuple(months)
    missing_income_ratio = next((month for month in series if month.income_ratio is None), None)
    income_ratio_summary = (
        RiskIndicator(
            None,
            None,
            f"income_ratio is unavailable in month {missing_income_ratio.period}: "
            "income must be positive",
        )
        if missing_income_ratio is not None and missing_income_ratio.income is not None
        else _extreme(series, "income_ratio")
    )
    return RiskSummary(
        series,
        _extreme(series, "mandatory_with_charges"),
        income_ratio_summary,
        _extreme(series, "budget_excess"),
        _extreme(series, "reserve_months", minimum=True),
    )
