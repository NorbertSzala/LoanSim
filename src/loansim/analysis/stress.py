"""User-defined stepwise nominal-rate stresses, calculated through core."""

from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal

from loansim.analysis.risk import HouseholdInputs, RiskSummary, evaluate_risk
from loansim.core.amortization import SimulationResult, simulate
from loansim.core.models import ZERO, ChargeCadence, require_decimal, require_money
from loansim.core.rates import (
    FixedRate,
    PeriodicallyFixedRate,
    RateObservation,
    RatePlan,
    VariableRate,
)
from loansim.data.codec import ScenarioSnapshot


@dataclass(frozen=True, slots=True)
class RateControl:
    period: int
    nominal_annual: Decimal

    def __post_init__(self) -> None:
        if type(self.period) is not int or self.period < 1:
            raise ValueError("control period must be positive")
        require_decimal(self.nominal_annual, "control nominal rate")
        if self.nominal_annual < 0:
            raise ValueError("control nominal rate must be nonnegative")


def expand_rate_controls(
    controls: tuple[RateControl, ...], *, first_period: int, last_period: int
) -> tuple[Decimal, ...]:
    """Hold each entered nominal rate until the next control month."""
    if (
        type(first_period) is not int
        or type(last_period) is not int
        or first_period < 1
        or last_period < first_period
    ):
        raise ValueError("period range is invalid")
    if not isinstance(controls, tuple) or not controls or controls[0].period != first_period:
        raise ValueError("first control must match the first shockable month")
    if (
        any(
            current.period >= following.period
            for current, following in zip(controls, controls[1:], strict=False)
        )
        or controls[-1].period > last_period
    ):
        raise ValueError("control months must be increasing and within the term")
    rates = []
    control_index = 0
    for period in range(first_period, last_period + 1):
        if control_index + 1 < len(controls) and controls[control_index + 1].period == period:
            control_index += 1
        rates.append(controls[control_index].nominal_annual)
    return tuple(rates)


def build_hypothetical_plan(
    original: RatePlan,
    *,
    term_months: int,
    controls: tuple[RateControl, ...],
    as_of_date: date,
) -> RatePlan:
    """Apply a user path to variable periods while preserving fixed protection."""
    if isinstance(original, FixedRate):
        raise ValueError("a fully fixed rate has no variable periods to stress")
    if isinstance(original, PeriodicallyFixedRate):
        first_period = original.fixed_months + 1
        if first_period > term_months:
            raise ValueError("fixed protection covers the complete term")
        follow_on = original.follow_on
    else:
        first_period = 1
        follow_on = original
    rates = expand_rate_controls(controls, first_period=first_period, last_period=term_months)
    margin = follow_on.margin if isinstance(follow_on, VariableRate) else Decimal("0")
    index_name = (
        follow_on.index_name
        if isinstance(follow_on, VariableRate)
        else "hypothetical total nominal"
    )
    variable = VariableRate(
        index_name,
        margin,
        tuple(
            RateObservation(period, nominal - margin, "hypothetical", "user stress path")
            for period, nominal in enumerate(rates, start=first_period)
        ),
        as_of_date,
    )
    if isinstance(original, PeriodicallyFixedRate):
        return PeriodicallyFixedRate(
            original.initial_nominal_annual, original.fixed_months, variable
        )
    return variable


@dataclass(frozen=True, slots=True)
class RateStressResult:
    baseline: SimulationResult
    stressed: SimulationResult
    financing_cost_difference: Decimal
    maximum_mandatory_burden_difference: Decimal
    controls: tuple[RateControl, ...]
    assumption: str = "hypothetical stepwise annual nominal rate; not a forecast"


def evaluate_rate_stress(
    snapshot: ScenarioSnapshot, controls: tuple[RateControl, ...]
) -> RateStressResult:
    """Re-simulate unchanged non-rate inputs under an explicit user path."""
    original = snapshot.rate_plan
    as_of = original.as_of_date if isinstance(original, VariableRate) else snapshot.terms.start_date
    stressed_plan = build_hypothetical_plan(
        original,
        term_months=snapshot.terms.term_months,
        controls=controls,
        as_of_date=as_of,
    )
    stressed = simulate(
        snapshot.terms, stressed_plan, snapshot.overpayments, charges=snapshot.charges
    )
    baseline_max = _maximum_mandatory_burden(snapshot.result)
    stressed_max = _maximum_mandatory_burden(stressed)
    return RateStressResult(
        snapshot.result,
        stressed,
        stressed.financing_cost - snapshot.result.financing_cost,
        stressed_max - baseline_max,
        controls,
    )


@dataclass(frozen=True, slots=True)
class IncomeControl:
    period: int
    monthly_income: Decimal

    def __post_init__(self) -> None:
        if type(self.period) is not int or self.period < 1:
            raise ValueError("income control period must be positive")
        require_money(self.monthly_income, "monthly_income")


def expand_income_controls(
    controls: tuple[IncomeControl, ...], *, last_period: int
) -> tuple[Decimal, ...]:
    """Hold a user-entered net income until its next model-month control."""
    if not controls or controls[0].period != 1:
        raise ValueError("first income control must be at month 1")
    if (
        any(
            first.period >= second.period
            for first, second in zip(controls, controls[1:], strict=False)
        )
        or controls[-1].period > last_period
    ):
        raise ValueError("income controls must increase within the loan term")
    index = 0
    values = []
    for period in range(1, last_period + 1):
        if index + 1 < len(controls) and controls[index + 1].period == period:
            index += 1
        values.append(controls[index].monthly_income)
    return tuple(values)


@dataclass(frozen=True, slots=True)
class StressAdjustments:
    rate_controls: tuple[RateControl, ...] | None = None
    income_controls: tuple[IncomeControl, ...] | None = None
    suspend_regular_extras: bool = False
    recurring_charge_replacements: tuple[tuple[int, Decimal], ...] = ()
    reserve_reduction: Decimal = ZERO

    def __post_init__(self) -> None:
        if type(self.suspend_regular_extras) is not bool:
            raise ValueError("suspend_regular_extras must be a boolean")
        require_money(self.reserve_reduction, "reserve_reduction")
        if len({index for index, _amount in self.recurring_charge_replacements}) != len(
            self.recurring_charge_replacements
        ):
            raise ValueError("recurring charge replacement index is duplicated")
        for index, amount in self.recurring_charge_replacements:
            if type(index) is not int or index < 0:
                raise ValueError("recurring charge index is invalid")
            require_money(amount, "recurring charge replacement", positive=True)


@dataclass(frozen=True, slots=True)
class StressOutcome:
    stressed: SimulationResult
    risk: RiskSummary
    financing_cost_difference: Decimal
    maximum_mandatory_burden_difference: Decimal
    income_path: tuple[Decimal, ...] | None
    adjusted_household: HouseholdInputs
    assumption: str = "explicit hypothetical stress inputs; not a forecast"


def evaluate_stress(
    snapshot: ScenarioSnapshot,
    household: HouseholdInputs,
    adjustments: StressAdjustments,
) -> StressOutcome:
    """Apply approved stress dimensions while leaving core formulas intact."""
    rate_plan = snapshot.rate_plan
    if adjustments.rate_controls is not None:
        as_of = (
            rate_plan.as_of_date
            if isinstance(rate_plan, VariableRate)
            else snapshot.terms.start_date
        )
        rate_plan = build_hypothetical_plan(
            rate_plan,
            term_months=snapshot.terms.term_months,
            controls=adjustments.rate_controls,
            as_of_date=as_of,
        )
    extras = (
        replace(snapshot.overpayments, regular_amount=ZERO, monthly_cap=None)
        if adjustments.suspend_regular_extras
        else snapshot.overpayments
    )
    charges = list(snapshot.charges)
    for index, new_amount in adjustments.recurring_charge_replacements:
        if index >= len(charges) or charges[index].cadence is not ChargeCadence.MONTHLY:
            raise ValueError("replacement must select a recurring charge")
        if new_amount < charges[index].amount:
            raise ValueError("replacement must not reduce a recurring charge")
        charges[index] = replace(charges[index], amount=new_amount)
    reserves = household.liquid_reserves
    if adjustments.reserve_reduction > ZERO:
        if reserves is None or adjustments.reserve_reduction > reserves:
            raise ValueError("reserve reduction exceeds available liquid reserves")
        household = replace(household, liquid_reserves=reserves - adjustments.reserve_reduction)
    income_path = (
        expand_income_controls(adjustments.income_controls, last_period=snapshot.terms.term_months)
        if adjustments.income_controls is not None
        else None
    )
    stressed = simulate(snapshot.terms, rate_plan, extras, charges=tuple(charges))
    risk = evaluate_risk(stressed, household, income_by_period=income_path)
    stressed_maximum_burden = risk.maximum_mandatory.value
    assert stressed_maximum_burden is not None
    return StressOutcome(
        stressed,
        risk,
        stressed.financing_cost - snapshot.result.financing_cost,
        stressed_maximum_burden - _maximum_mandatory_burden(snapshot.result),
        income_path,
        household,
    )


def _maximum_mandatory_burden(result: SimulationResult) -> Decimal:
    maximum = evaluate_risk(result, HouseholdInputs()).maximum_mandatory.value
    assert maximum is not None
    return maximum
