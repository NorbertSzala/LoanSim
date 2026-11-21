"""Hand-checked Pareto cases for explicitly minimized objective vectors."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

import pytest

from loansim.analysis.optimization import ParetoPoint, pareto_frontier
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


def _saved(key: str, amount: str, rate: str) -> SavedScenario:
    terms = LoanTerms(Decimal(amount), 1, date(2027, 1, 1), InstallmentType.ANNUITY)
    rate_plan = FixedRate(Decimal(rate))
    extras = OverpaymentPlan()
    snapshot = ScenarioSnapshot(
        {}, {}, terms, rate_plan, extras, (), simulate(terms, rate_plan, extras)
    )
    return SavedScenario(key, key, "#112233", "", "", "", "0.1.0", snapshot)


def test_frontier_excludes_strictly_dominated_point() -> None:
    # A regressed <= comparison would retain the (5, 8) point.
    points = (
        ParetoPoint("low-cost", (Decimal("3"), Decimal("7"))),
        ParetoPoint("low-risk", (Decimal("6"), Decimal("4"))),
        ParetoPoint("dominated", (Decimal("5"), Decimal("8"))),
    )

    assert tuple(point.key for point in pareto_frontier(points)) == ("low-cost", "low-risk")


def test_frontier_retains_equal_tradeoffs_and_input_order() -> None:
    # Equal objective vectors are ties, not strict dominance.
    points = (
        ParetoPoint("first", (Decimal("2"), Decimal("7"))),
        ParetoPoint("second", (Decimal("2"), Decimal("7"))),
        ParetoPoint("other-tradeoff", (Decimal("4"), Decimal("3"))),
    )

    assert tuple(point.key for point in pareto_frontier(points)) == (
        "first",
        "second",
        "other-tradeoff",
    )


def test_frontier_uses_required_payment_as_third_objective() -> None:
    points = (
        ParetoPoint("balanced", (Decimal("5"), Decimal("5"), Decimal("5"))),
        ParetoPoint("higher-payment", (Decimal("5"), Decimal("5"), Decimal("6"))),
        ParetoPoint("lower-cost", (Decimal("4"), Decimal("6"), Decimal("5"))),
    )

    assert tuple(point.key for point in pareto_frontier(points)) == ("balanced", "lower-cost")


@pytest.mark.parametrize(
    ("points", "reason"),
    [
        ((ParetoPoint("a", ()),), "objective"),
        (
            (
                ParetoPoint("a", (Decimal("1"),)),
                ParetoPoint("b", (Decimal("1"), Decimal("2"))),
            ),
            "dimension",
        ),
        (
            (
                ParetoPoint("a", (Decimal("1"),)),
                ParetoPoint("a", (Decimal("2"),)),
            ),
            "key",
        ),
        ((ParetoPoint("a", (Decimal("NaN"),)),), "finite"),
    ],
)
def test_frontier_rejects_ambiguous_or_invalid_vectors(
    points: tuple[ParetoPoint, ...], reason: str
) -> None:
    with pytest.raises(ValueError, match=reason):
        pareto_frontier(points)


def test_cost_order_uses_comparable_modeled_financing_cost_and_keeps_ties() -> None:
    from loansim.analysis.optimization import rank_financing_cost

    first = _saved("first", "1000.00", "0.12")
    cheapest = _saved("cheapest", "1000.00", "0")
    tied = _saved("tied", "1000.00", "0")

    order = rank_financing_cost((first, cheapest, tied))

    assert order.costs == (
        ("cheapest", Decimal("0.00")),
        ("tied", Decimal("0.00")),
        ("first", Decimal("10.00")),
    )
    assert order.best_ids == ("cheapest", "tied")
    assert order.mismatch_reasons == ()
    assert order.conditional is False


def test_cost_order_refuses_mixed_principal() -> None:
    from loansim.analysis.optimization import rank_financing_cost

    order = rank_financing_cost(
        (_saved("small", "1000.00", "0.12"), _saved("large", "2000.00", "0"))
    )

    assert order.best_ids == ()
    assert "purchase_loan" in order.mismatch_reasons


def test_cost_order_discloses_hypothetical_future_path() -> None:
    from loansim.analysis.optimization import rank_financing_cost

    fixed = _saved("fixed", "1000.00", "0.12")
    variable_plan = VariableRate(
        "user index",
        Decimal("0"),
        (RateObservation(1, Decimal("0.06"), "hypothetical", "manual"),),
        date(2026, 12, 1),
    )
    snapshot = replace(
        fixed.snapshot,
        rate_plan=variable_plan,
        result=simulate(fixed.snapshot.terms, variable_plan, fixed.snapshot.overpayments),
    )
    variable = replace(fixed, id="variable", snapshot=snapshot)

    order = rank_financing_cost((fixed, variable))

    assert order.best_ids == ("variable",)
    assert order.conditional is True


def _property_snapshot() -> ScenarioSnapshot:
    terms = LoanTerms(
        Decimal("1500.00"),
        1,
        date(2027, 1, 1),
        InstallmentType.ANNUITY,
        property_price=Decimal("2000.00"),
        down_payment=Decimal("500.00"),
    )
    rate = FixedRate(Decimal("0"))
    extras = OverpaymentPlan()
    return ScenarioSnapshot({}, {}, terms, rate, extras, (), simulate(terms, rate, extras))


def _two_month_property_snapshot() -> ScenarioSnapshot:
    terms = LoanTerms(
        Decimal("1000.00"),
        2,
        date(2027, 1, 1),
        InstallmentType.ANNUITY,
        property_price=Decimal("1250.00"),
        down_payment=Decimal("250.00"),
    )
    rate = FixedRate(Decimal("0.12"))
    extras = OverpaymentPlan()
    return ScenarioSnapshot({}, {}, terms, rate, extras, (), simulate(terms, rate, extras))


def test_search_financial_effects_of_term_extra_and_rate_type() -> None:
    from loansim.analysis.optimization import SearchSpace, search_candidates

    fixed = FixedRate(Decimal("0.12"))
    variable = VariableRate(
        "manual",
        Decimal("0"),
        (
            RateObservation(1, Decimal("0.06"), "hypothetical", "user path"),
            RateObservation(2, Decimal("0.06"), "hypothetical", "user path"),
        ),
        date(2026, 12, 1),
    )
    result = search_candidates(
        _two_month_property_snapshot(),
        SearchSpace(
            down_payments=(Decimal("250.00"),),
            term_months=(1, 2),
            installment_types=(InstallmentType.ANNUITY,),
            rate_plans=(fixed, variable),
            monthly_extras=(Decimal("0.00"), Decimal("100.00")),
        ),
    )

    # Hand schedule: 12% monthly interest is 10.00, then 5.02 without an extra
    # or 4.02 after a 100.00 extra principal payment following the first 507.51.
    assert [item.financing_cost for item in result.candidates] == [
        Decimal("10.00"),
        Decimal("10.00"),
        Decimal("5.00"),
        Decimal("5.00"),
        Decimal("15.02"),
        Decimal("14.02"),
        Decimal("7.51"),
        Decimal("7.01"),
    ]
    assert result.candidates[4].max_mandatory == Decimal("507.51")
    assert result.candidates[5].max_mandatory == Decimal("507.51")
    assert result.candidates[6].conditional is True
    assert result.pareto_ids == ("candidate-3", "candidate-4", "candidate-8")
    assert result.cheapest_within_down_payment_ids == ("candidate-3", "candidate-4")


def test_search_reports_each_explicit_limit_and_core_infeasibility() -> None:
    from loansim.analysis.optimization import SearchConstraints, SearchSpace, search_candidates

    snapshot = _two_month_property_snapshot()
    space = SearchSpace(
        down_payments=(Decimal("250.00"),),
        term_months=(2,),
        installment_types=(InstallmentType.ANNUITY,),
        rate_plans=(FixedRate(Decimal("0.12")),),
        monthly_extras=(Decimal("100.00"),),
    )
    for limits, reason in (
        (
            SearchConstraints(max_monthly_outflow=Decimal("607.50")),
            "maximum monthly outflow exceeds limit",
        ),
        (
            SearchConstraints(max_mandatory=Decimal("507.50")),
            "maximum mandatory payment exceeds limit",
        ),
        (SearchConstraints(max_initial_cash=Decimal("249.99")), "initial cash exceeds limit"),
    ):
        result = search_candidates(snapshot, space, limits)
        assert result.candidates[0].infeasible_reason == reason
        assert result.pareto_ids == ()

    capped = OverpaymentPlan(monthly_cap=Decimal("600.00"))
    capped_snapshot = replace(
        snapshot,
        overpayments=capped,
        result=simulate(snapshot.terms, snapshot.rate_plan, capped),
    )
    terms = replace(space, term_months=(1, 2), monthly_extras=(Decimal("0.00"),))
    result = search_candidates(capped_snapshot, terms)
    assert result.candidates[0].infeasible_reason is not None
    assert "cap" in result.candidates[0].infeasible_reason
    assert result.candidates[1].infeasible_reason is None


def test_explicit_search_reconciles_cost_cash_payment_and_pareto() -> None:
    from loansim.analysis.optimization import SearchSpace, search_candidates

    space = SearchSpace(
        down_payments=(Decimal("500.00"), Decimal("1000.00")),
        term_months=(1,),
        installment_types=(InstallmentType.ANNUITY,),
        rate_plans=(FixedRate(Decimal("0")), FixedRate(Decimal("0.12"))),
        monthly_extras=(Decimal("0.00"),),
    )

    result = search_candidates(_property_snapshot(), space)

    assert result.combination_count == 4
    assert [(c.financing_cost, c.initial_cash, c.max_mandatory) for c in result.candidates] == [
        (Decimal("0.00"), Decimal("500.00"), Decimal("1500.00")),
        (Decimal("15.00"), Decimal("500.00"), Decimal("1515.00")),
        (Decimal("0.00"), Decimal("1000.00"), Decimal("1000.00")),
        (Decimal("10.00"), Decimal("1000.00"), Decimal("1010.00")),
    ]
    assert result.pareto_ids == ("candidate-1", "candidate-3")
    assert result.cheapest_within_down_payment_ids == ("candidate-1", "candidate-3")


def test_group_cost_minima_preserve_ties_and_exclude_infeasible() -> None:
    from loansim.analysis.optimization import SearchConstraints, SearchSpace, search_candidates

    space = SearchSpace(
        down_payments=(Decimal("500.00"), Decimal("1000.00")),
        term_months=(1,),
        installment_types=(InstallmentType.ANNUITY,),
        rate_plans=(FixedRate(Decimal("0")), FixedRate(Decimal("0.12"))),
        monthly_extras=(Decimal("0.00"), Decimal("10.00")),
    )
    result = search_candidates(
        _property_snapshot(), space, SearchConstraints(max_mandatory=Decimal("1200.00"))
    )

    assert result.cheapest_within_down_payment_ids == ("candidate-5", "candidate-6")


def test_mandatory_search_limit_includes_due_mandatory_charges_only() -> None:
    from loansim.analysis.optimization import SearchConstraints, SearchSpace, search_candidates

    base = _property_snapshot()
    mandatory = Charge(
        Decimal("40.00"),
        ChargeCategory.MANDATORY_CREDIT,
        ChargeCadence.MONTHLY,
        ChargeFunding.OWN_FUNDS,
        ChargePayee.LENDER,
        due_period=1,
    )
    optional = replace(mandatory, category=ChargeCategory.OPTIONAL_CREDIT, amount=Decimal("30.00"))
    snapshot = replace(base, charges=(mandatory, optional))
    space = SearchSpace(
        down_payments=(Decimal("500.00"),),
        term_months=(1,),
        installment_types=(InstallmentType.ANNUITY,),
        rate_plans=(FixedRate(Decimal("0")),),
        monthly_extras=(Decimal("0.00"),),
    )

    result = search_candidates(snapshot, space, SearchConstraints(max_mandatory=Decimal("1539.00")))

    assert result.candidates[0].max_mandatory == Decimal("1540.00")
    assert result.candidates[0].max_monthly_outflow == Decimal("1570.00")
    assert result.candidates[0].infeasible_reason == "maximum mandatory payment exceeds limit"


def test_explicit_search_marks_constraint_violations_without_dropping_candidates() -> None:
    from loansim.analysis.optimization import SearchConstraints, SearchSpace, search_candidates

    space = SearchSpace(
        down_payments=(Decimal("500.00"), Decimal("1000.00")),
        term_months=(1,),
        installment_types=(InstallmentType.ANNUITY,),
        rate_plans=(FixedRate(Decimal("0")),),
        monthly_extras=(Decimal("0.00"),),
    )

    result = search_candidates(
        _property_snapshot(), space, SearchConstraints(max_mandatory=Decimal("1200.00"))
    )

    assert result.combination_count == 2
    assert result.candidates[0].infeasible_reason == "maximum mandatory payment exceeds limit"
    assert result.candidates[1].infeasible_reason is None
    assert result.pareto_ids == ("candidate-2",)


def test_explicit_search_rejects_more_than_1000_combinations_before_simulation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import loansim.analysis.optimization as optimization
    from loansim.analysis.optimization import SearchSpace, search_candidates

    space = SearchSpace(
        down_payments=(Decimal("500.00"),),
        term_months=tuple(range(1, 1002)),
        installment_types=(InstallmentType.ANNUITY,),
        rate_plans=(FixedRate(Decimal("0")),),
        monthly_extras=(Decimal("0.00"),),
    )

    def forbidden_simulation(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("candidate simulation ran before limit validation")

    monkeypatch.setattr(optimization, "simulate", forbidden_simulation)
    with pytest.raises(ValueError, match="1000"):
        search_candidates(_property_snapshot(), space)


def test_explicit_search_accepts_exactly_1000_combinations() -> None:
    from loansim.analysis.optimization import SearchSpace, search_candidates

    space = SearchSpace(
        down_payments=(Decimal("500.00"),),
        term_months=(1,),
        installment_types=(InstallmentType.ANNUITY,),
        rate_plans=tuple(FixedRate(Decimal(index) / Decimal("100000")) for index in range(1000)),
        monthly_extras=(Decimal("0.00"),),
    )

    result = search_candidates(_property_snapshot(), space)

    assert result.combination_count == 1000
    assert len(result.candidates) == 1000
    assert result.candidates[0].financing_cost == Decimal("0.00")
    assert result.candidates[-1].financing_cost == Decimal("1.25")
