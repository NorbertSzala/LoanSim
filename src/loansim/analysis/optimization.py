"""Transparent Pareto filtering for explicitly minimized, feasible objectives."""

from dataclasses import dataclass, replace
from decimal import Decimal, DecimalException
from itertools import product
from math import prod

from loansim.analysis.comparison import cost_mismatch_reasons, project_scenario
from loansim.core.amortization import simulate
from loansim.core.models import ZERO, ChargeCategory, InstallmentType, require_money
from loansim.core.rates import FixedRate, PeriodicallyFixedRate, RatePlan, VariableRate
from loansim.data.codec import ScenarioSnapshot
from loansim.data.repository import SavedScenario


@dataclass(frozen=True, slots=True)
class CostRanking:
    costs: tuple[tuple[str, Decimal], ...]
    best_ids: tuple[str, ...]
    mismatch_reasons: tuple[str, ...]
    conditional: bool


def rank_financing_cost(scenarios: tuple[SavedScenario, ...]) -> CostRanking:
    """Order comparable modeled costs, flagging assumed future-rate paths."""
    if len(scenarios) < 2 or len({scenario.id for scenario in scenarios}) != len(scenarios):
        raise ValueError("cost ranking needs at least two distinct scenarios")
    projections = tuple(project_scenario(scenario) for scenario in scenarios)
    reasons = tuple(
        dict.fromkeys(
            reason
            for candidate in scenarios[1:]
            for reason in cost_mismatch_reasons(scenarios[0], candidate)
        )
    )
    costs = tuple((item.scenario_id, item.costs.financing_cost) for item in projections)
    conditional = any(
        point.rate_source_kind in ("hypothetical", "constant_future")
        for item in projections
        for point in item.points
    )
    if reasons:
        return CostRanking(costs, (), reasons, conditional)
    ordered = tuple(sorted(costs, key=lambda item: item[1]))
    best = ordered[0][1]
    return CostRanking(
        ordered,
        tuple(key for key, cost in ordered if cost == best),
        (),
        conditional,
    )


@dataclass(frozen=True, slots=True)
class ParetoPoint:
    key: str
    objectives: tuple[Decimal, ...]


def pareto_frontier(points: tuple[ParetoPoint, ...]) -> tuple[ParetoPoint, ...]:
    """Keep points no other point strictly dominates; preserve ties and order.

    Every objective is minimized. Callers must filter infeasible candidates and
    disclose what each objective measures before presenting a financial result.
    """
    if not points:
        return ()
    dimension = len(points[0].objectives)
    if dimension == 0:
        raise ValueError("at least one objective is required")
    seen: set[str] = set()
    for point in points:
        if not point.key or point.key in seen:
            raise ValueError("each point needs a unique nonempty key")
        seen.add(point.key)
        if len(point.objectives) != dimension:
            raise ValueError("all objective vectors must have the same dimension")
        if any(
            not isinstance(value, Decimal) or not value.is_finite() for value in point.objectives
        ):
            raise ValueError("objective values must be finite Decimal values")

    return tuple(
        candidate
        for candidate in points
        if not any(
            all(
                left <= right
                for left, right in zip(other.objectives, candidate.objectives, strict=True)
            )
            and any(
                left < right
                for left, right in zip(other.objectives, candidate.objectives, strict=True)
            )
            for other in points
            if other.key != candidate.key
        )
    )


@dataclass(frozen=True, slots=True)
class SearchSpace:
    down_payments: tuple[Decimal, ...]
    term_months: tuple[int, ...]
    installment_types: tuple[InstallmentType, ...]
    rate_plans: tuple[RatePlan, ...]
    monthly_extras: tuple[Decimal, ...]


@dataclass(frozen=True, slots=True)
class SearchConstraints:
    max_monthly_outflow: Decimal | None = None
    max_mandatory: Decimal | None = None
    max_initial_cash: Decimal | None = None

    def __post_init__(self) -> None:
        for name in ("max_monthly_outflow", "max_mandatory", "max_initial_cash"):
            amount = getattr(self, name)
            if amount is not None:
                require_money(amount, name)


@dataclass(frozen=True, slots=True)
class SearchCandidate:
    key: str
    down_payment: Decimal
    term_months: int
    installment_type: InstallmentType
    rate_plan: RatePlan
    monthly_extra: Decimal
    financing_cost: Decimal | None
    initial_cash: Decimal | None
    max_mandatory: Decimal | None
    max_monthly_outflow: Decimal | None
    effective_months: int | None
    infeasible_reason: str | None
    conditional: bool


@dataclass(frozen=True, slots=True)
class SearchResult:
    combination_count: int
    candidates: tuple[SearchCandidate, ...]
    pareto_ids: tuple[str, ...]
    cheapest_within_down_payment_ids: tuple[str, ...] = ()


def _validate_search_space(snapshot: ScenarioSnapshot, space: SearchSpace) -> tuple[int, Decimal]:
    property_price = snapshot.terms.property_price
    if property_price is None:
        raise ValueError("property price is required to vary down payment")
    axes = (
        space.down_payments,
        space.term_months,
        space.installment_types,
        space.rate_plans,
        space.monthly_extras,
    )
    if any(not isinstance(axis, tuple) or not axis for axis in axes):
        raise ValueError("each search axis must be a nonempty explicit tuple")
    count = prod(len(axis) for axis in axes)
    if count > 1000:
        raise ValueError("search exceeds the 1000-combination limit")
    if any(len(set(axis)) != len(axis) for axis in axes):
        raise ValueError("search axes cannot contain duplicate values")
    for down_payment in space.down_payments:
        require_money(down_payment, "down_payment")
        if down_payment >= property_price:
            raise ValueError("down_payment must be below property price")
    if any(type(term) is not int or term < 1 for term in space.term_months):
        raise ValueError("term_months must contain positive integers")
    if any(not isinstance(kind, InstallmentType) for kind in space.installment_types):
        raise ValueError("installment_types contains an unsupported value")
    if any(
        not isinstance(plan, (FixedRate, VariableRate, PeriodicallyFixedRate))
        for plan in space.rate_plans
    ):
        raise ValueError("rate_plans contains an unsupported value")
    for extra in space.monthly_extras:
        require_money(extra, "monthly_extra")
    return count, property_price


def search_candidates(
    snapshot: ScenarioSnapshot,
    space: SearchSpace,
    constraints: SearchConstraints | None = None,
) -> SearchResult:
    """Evaluate every explicit candidate through core and retain infeasible reasons."""
    count, property_price = _validate_search_space(snapshot, space)
    limits = constraints or SearchConstraints()
    candidates = []
    for ordinal, (down_payment, term, installment, rate_plan, extra) in enumerate(
        product(
            space.down_payments,
            space.term_months,
            space.installment_types,
            space.rate_plans,
            space.monthly_extras,
        ),
        start=1,
    ):
        key = f"candidate-{ordinal}"
        terms = replace(
            snapshot.terms,
            purchase_loan=property_price - down_payment,
            down_payment=down_payment,
            term_months=term,
            installment_type=installment,
        )
        plan = replace(snapshot.overpayments, regular_amount=extra)
        try:
            result = simulate(terms, rate_plan, plan, charges=snapshot.charges)
        except (ValueError, DecimalException) as error:
            candidates.append(
                SearchCandidate(
                    key,
                    down_payment,
                    term,
                    installment,
                    rate_plan,
                    extra,
                    None,
                    None,
                    None,
                    None,
                    None,
                    str(error),
                    False,
                )
            )
            continue
        initial_cash = result.acquisition_date_own_funds
        if initial_cash is None:
            raise ValueError("search result lacks acquisition-date cash")
        mandatory_charges: dict[int, Decimal] = {}
        for event in result.charge_events:
            if event.charge.category is ChargeCategory.MANDATORY_CREDIT:
                mandatory_charges[event.period] = (
                    mandatory_charges.get(event.period, ZERO) + event.cash_outflow
                )
        max_mandatory = max(
            row.mandatory_payment + mandatory_charges.get(row.period, ZERO) for row in result.rows
        )
        max_outflow = max(row.actual_cash_outflow for row in result.rows)
        reason = None
        if limits.max_monthly_outflow is not None and max_outflow > limits.max_monthly_outflow:
            reason = "maximum monthly outflow exceeds limit"
        elif limits.max_mandatory is not None and max_mandatory > limits.max_mandatory:
            reason = "maximum mandatory payment exceeds limit"
        elif limits.max_initial_cash is not None and initial_cash > limits.max_initial_cash:
            reason = "initial cash exceeds limit"
        conditional = any(
            row.rate_source_kind in ("hypothetical", "constant_future") for row in result.rows
        )
        candidates.append(
            SearchCandidate(
                key,
                down_payment,
                term,
                installment,
                rate_plan,
                extra,
                result.financing_cost,
                initial_cash,
                max_mandatory,
                max_outflow,
                result.effective_months,
                reason,
                conditional,
            )
        )
    frontier = pareto_frontier(
        tuple(
            ParetoPoint(
                item.key,
                (item.financing_cost, item.initial_cash, item.max_mandatory),
            )
            for item in candidates
            if item.infeasible_reason is None
            and item.financing_cost is not None
            and item.initial_cash is not None
            and item.max_mandatory is not None
        )
    )
    group_minimum: dict[Decimal, Decimal] = {}
    for item in candidates:
        if item.infeasible_reason is None and item.financing_cost is not None:
            previous = group_minimum.get(item.down_payment)
            if previous is None or item.financing_cost < previous:
                group_minimum[item.down_payment] = item.financing_cost
    cheapest = tuple(
        item.key
        for item in candidates
        if item.infeasible_reason is None
        and item.financing_cost is not None
        and item.financing_cost == group_minimum.get(item.down_payment)
    )
    return SearchResult(count, tuple(candidates), tuple(point.key for point in frontier), cheapest)
