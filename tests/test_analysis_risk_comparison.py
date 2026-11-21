"""Independent risk trade-off and unavailable-comparison cases."""

from dataclasses import replace
from datetime import date
from decimal import Decimal

from loansim.analysis.risk import HouseholdInputs
from loansim.core.amortization import simulate
from loansim.core.models import InstallmentType, LoanTerms, OverpaymentPlan
from loansim.core.rates import FixedRate
from loansim.data.codec import ScenarioSnapshot
from loansim.data.repository import SavedScenario


def _risk_pair() -> tuple[SavedScenario, SavedScenario]:
    terms = LoanTerms(Decimal("1000.00"), 2, date(2027, 1, 1), InstallmentType.ANNUITY)
    fast_rate = FixedRate(Decimal("0"))
    fast_extras = OverpaymentPlan(regular_amount=Decimal("500.00"))
    slow_rate = FixedRate(Decimal("0.12"))
    slow_extras = OverpaymentPlan()
    fast = SavedScenario(
        "fast",
        "Fast",
        "#112233",
        "",
        "",
        "",
        "0.1.0",
        ScenarioSnapshot(
            {}, {}, terms, fast_rate, fast_extras, (), simulate(terms, fast_rate, fast_extras)
        ),
    )
    slow = SavedScenario(
        "slow",
        "Slow",
        "#112233",
        "",
        "",
        "",
        "0.1.0",
        ScenarioSnapshot(
            {}, {}, terms, slow_rate, slow_extras, (), simulate(terms, slow_rate, slow_extras)
        ),
    )
    return fast, slow


def test_risk_comparison_exposes_conflicting_criteria_without_score() -> None:
    from loansim.analysis.risk_comparison import compare_risk

    fast, slow = _risk_pair()
    comparison = compare_risk(
        (fast, slow),
        HouseholdInputs(
            monthly_income=Decimal("2000.00"),
            fixed_expenses=Decimal("500.00"),
            liquid_reserves=Decimal("2000.00"),
            monthly_loan_limit=Decimal("600.00"),
        ),
    )

    assert comparison.mismatch_reasons == ()
    assert comparison.summaries[0].maximum_mandatory.value == Decimal("500.00")
    assert comparison.summaries[1].maximum_mandatory.value == Decimal("507.51")
    assert comparison.summaries[0].maximum_budget_excess.value == Decimal("400.00")
    assert comparison.summaries[1].maximum_budget_excess.value == Decimal("0.00")
    assert comparison.best_ids["maximum_mandatory"] == ("fast",)
    assert comparison.best_ids["maximum_budget_excess"] == ("slow",)
    assert comparison.conflicting is True


def test_risk_comparison_suppresses_winners_when_baseline_or_inputs_differ() -> None:
    from loansim.analysis.risk_comparison import compare_risk

    fast, slow = _risk_pair()
    changed_terms = replace(slow.snapshot.terms, purchase_loan=Decimal("900.00"))
    changed_snapshot = replace(
        slow.snapshot,
        terms=changed_terms,
        result=simulate(changed_terms, slow.snapshot.rate_plan, slow.snapshot.overpayments),
    )
    changed = replace(slow, snapshot=changed_snapshot)

    mixed = compare_risk((fast, changed), HouseholdInputs())
    missing = compare_risk((fast, slow), HouseholdInputs())
    zero_income = compare_risk((fast, slow), HouseholdInputs(monthly_income=Decimal("0.00")))

    assert mixed.mismatch_reasons == ("purchase_loan",)
    assert all(not winners for winners in mixed.best_ids.values())
    assert missing.best_ids["maximum_income_ratio"] == ()
    assert missing.summaries[0].maximum_income_ratio.reason is not None
    assert zero_income.best_ids["maximum_income_ratio"] == ()
    assert zero_income.summaries[0].maximum_income_ratio.value is None
