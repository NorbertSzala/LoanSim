"""Auditable per-scenario series and cost categories from result snapshots."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date
from decimal import MAX_EMAX, MIN_EMIN, ROUND_HALF_UP, Context, Decimal, localcontext
from functools import wraps
from typing import ParamSpec, TypeVar

from loansim.core.models import ZERO, ChargeCategory
from loansim.data.repository import SavedScenario

P = ParamSpec("P")
T = TypeVar("T")
_ANALYSIS_CONTEXT = Context(prec=50, rounding=ROUND_HALF_UP, Emin=MIN_EMIN, Emax=MAX_EMAX)


def analysis_precision(function: Callable[P, T]) -> Callable[P, T]:
    """Keep monetary projections independent of the caller's Decimal context."""

    @wraps(function)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
        with localcontext(_ANALYSIS_CONTEXT):
            return function(*args, **kwargs)

    return wrapped


@dataclass(frozen=True, slots=True)
class SeriesPoint:
    period: int
    date: date
    balance: Decimal
    mandatory_payment: Decimal
    actual_cash_outflow: Decimal
    cumulative_interest: Decimal
    cumulative_financing_cost: Decimal
    nominal_annual: Decimal | None
    rate_source_kind: str | None
    rate_source_name: str | None
    remaining_months: int


@dataclass(frozen=True, slots=True)
class CostBreakdown:
    interest: Decimal
    mandatory_charges: Decimal
    optional_charges: Decimal
    acquisition_charges: Decimal
    financing_cost: Decimal


@dataclass(frozen=True, slots=True)
class ScenarioProjection:
    scenario_id: str
    name: str
    color: str
    engine_version: str
    convention_id: str
    points: tuple[SeriesPoint, ...]
    costs: CostBreakdown


_TERM_FIELDS = (
    "purchase_loan",
    "start_date",
    "term_months",
    "installment_type",
    "currency",
    "property_price",
    "down_payment",
)


def assumption_differences(scenarios: tuple[SavedScenario, ...]) -> tuple[str, ...]:
    """Name changed stored inputs without deciding whether a comparison is fair."""
    if len(scenarios) < 2:
        return ()
    different = [
        field
        for field in _TERM_FIELDS
        if len({getattr(scenario.snapshot.terms, field) for scenario in scenarios}) > 1
    ]
    for name, values in (
        ("rate_plan", (scenario.snapshot.rate_plan for scenario in scenarios)),
        ("overpayments", (scenario.snapshot.overpayments for scenario in scenarios)),
        ("charges", (scenario.snapshot.charges for scenario in scenarios)),
        ("convention_id", (scenario.snapshot.result.convention_id for scenario in scenarios)),
        ("engine_version", (scenario.engine_version for scenario in scenarios)),
    ):
        if name == "charges":
            charge_sets = tuple(
                Counter(replace(charge, name="") for charge in scenario.snapshot.charges)
                for scenario in scenarios
            )
            changed = any(charges != charge_sets[0] for charges in charge_sets[1:])
        else:
            changed = len(set(values)) > 1
        if changed:
            different.append(name)
    return tuple(different)


def cost_mismatch_reasons(reference: SavedScenario, candidate: SavedScenario) -> tuple[str, ...]:
    """Identify different baseline conditions that suppress a direct cost delta."""
    differences = assumption_differences((reference, candidate))
    baseline_fields = {
        "purchase_loan",
        "start_date",
        "currency",
        "charges",
        "convention_id",
        "engine_version",
    }
    return tuple(field for field in differences if field in baseline_fields)


@analysis_precision
def financing_cost_difference(reference: SavedScenario, candidate: SavedScenario) -> Decimal | None:
    """Return candidate minus reference cost only under matching baseline conditions."""
    if cost_mismatch_reasons(reference, candidate):
        return None
    return candidate.snapshot.result.financing_cost - reference.snapshot.result.financing_cost


@analysis_precision
def project_scenario(saved: SavedScenario) -> ScenarioProjection:
    """Project exact saved rows; reject totals that disagree with their components."""
    result = saved.snapshot.result
    events = result.charge_events
    mandatory = sum(
        (
            event.charge.amount
            for event in events
            if event.charge.category is ChargeCategory.MANDATORY_CREDIT
        ),
        ZERO,
    )
    optional = sum(
        (
            event.charge.amount
            for event in events
            if event.charge.category is ChargeCategory.OPTIONAL_CREDIT
        ),
        ZERO,
    )
    acquisition = sum(
        (
            event.charge.amount
            for event in events
            if event.charge.category is ChargeCategory.ACQUISITION
        ),
        ZERO,
    )
    interest = sum((row.interest for row in result.rows), ZERO)
    financing_cost = interest + mandatory + optional
    origination_cash = sum((event.cash_outflow for event in events if event.period == 0), ZERO)
    cash_outflow = origination_cash + sum((row.actual_cash_outflow for row in result.rows), ZERO)
    if (
        interest != result.total_interest
        or mandatory + optional != result.total_financing_charges
        or financing_cost != result.financing_cost
        or cash_outflow != result.total_cash_outflow
        or result.effective_months != len(result.rows)
    ):
        raise ValueError("saved scenario cost totals do not reconcile")

    def period_charges(period: int) -> Decimal:
        return sum(
            (
                event.charge.amount
                for event in events
                if event.period == period
                and event.charge.category
                in (ChargeCategory.MANDATORY_CREDIT, ChargeCategory.OPTIONAL_CREDIT)
            ),
            ZERO,
        )

    cumulative_cost = period_charges(0)
    cumulative_interest = ZERO
    points = [
        SeriesPoint(
            0,
            saved.snapshot.terms.start_date,
            result.initial_debt,
            ZERO,
            origination_cash,
            ZERO,
            cumulative_cost,
            None,
            None,
            None,
            result.effective_months,
        )
    ]
    for row in result.rows:
        cumulative_interest += row.interest
        cumulative_cost += row.interest + period_charges(row.period)
        points.append(
            SeriesPoint(
                row.period,
                row.payment_date,
                row.closing_balance,
                row.mandatory_payment,
                row.actual_cash_outflow,
                cumulative_interest,
                cumulative_cost,
                row.nominal_annual,
                row.rate_detail.source_kind,
                row.rate_detail.source_name,
                result.effective_months - row.period,
            )
        )
    if points[-1].cumulative_financing_cost != financing_cost:
        raise ValueError("saved scenario cost series does not reconcile")
    return ScenarioProjection(
        saved.id,
        saved.name,
        saved.color,
        saved.engine_version,
        result.convention_id,
        tuple(points),
        CostBreakdown(interest, mandatory, optional, acquisition, financing_cost),
    )
