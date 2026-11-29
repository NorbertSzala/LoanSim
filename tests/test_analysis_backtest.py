"""Historical-rate scenarios reuse core cash flows and preserve assumptions."""

from datetime import date
from decimal import Decimal
from typing import cast

import pytest

from loansim.analysis.backtest import run_historical_backtest
from loansim.core.models import InstallmentType, LoanTerms, OverpaymentPlan
from loansim.core.rates import RateObservation, VariableRate


def _terms() -> LoanTerms:
    return LoanTerms(Decimal("1000.00"), 2, date(2025, 1, 1), InstallmentType.DECLINING)


def _rate_plan(*, future_second_month: bool) -> VariableRate:
    observations = [
        RateObservation(
            1,
            Decimal("0.12"),
            "historical",
            "Synthetic TEST rate, user-supplied and unverified",
            observed_on=date(2024, 12, 31),
            published_on=date(2024, 12, 31),
        )
    ]
    if not future_second_month:
        observations.append(
            RateObservation(
                2,
                Decimal("0.24"),
                "historical",
                "Synthetic TEST rate, user-supplied and unverified",
                observed_on=date(2025, 1, 31),
                published_on=date(2025, 1, 31),
            )
        )
    return VariableRate(
        "TEST INDEX",
        Decimal("0"),
        tuple(observations),
        date(2025, 1, 15) if future_second_month else date(2025, 2, 1),
    )


def test_backtest_reuses_core_result_and_preserves_source_version() -> None:
    original: dict[str, object] = {"name": "Fictional mortgage"}
    outcome = run_historical_backtest(
        _terms(),
        _rate_plan(future_second_month=False),
        OverpaymentPlan(),
        (),
        original_inputs=original,
        derived_inputs={},
        series_sha256="a" * 64,
        source_verified=False,
        source_classifications=("observed",),
        mapping_assumption="Latest pre-month publication; monthly reset; 31-day limit",
    )

    assert [row.interest for row in outcome.snapshot.result.rows] == [
        Decimal("10.00"),
        Decimal("10.00"),
    ]
    assert outcome.snapshot.result.rows[-1].closing_balance == Decimal("0.00")
    assert outcome.historical_months == 2
    assert outcome.future_constant_months == 0
    assert outcome.snapshot.original_inputs["historical_series_sha256"] == "a" * 64
    provenance = cast(dict[str, object], outcome.snapshot.original_inputs["historical_backtest"])
    assert provenance["source_verified"] is False
    assert provenance["source_classifications"] == ["observed"]
    assert "historical_series_sha256" not in original


def test_backtest_labels_unobserved_future_as_constant_rate_scenario() -> None:
    outcome = run_historical_backtest(
        _terms(),
        _rate_plan(future_second_month=True),
        OverpaymentPlan(),
        (),
        original_inputs={},
        derived_inputs={},
        series_sha256="a" * 64,
        source_verified=False,
        source_classifications=("observed",),
        mapping_assumption="Latest pre-month publication; monthly reset; 31-day limit",
    )

    assert [row.rate_source_kind for row in outcome.snapshot.result.rows] == [
        "historical",
        "constant_future",
    ]
    assert outcome.historical_months == 1
    assert outcome.future_constant_months == 1
    assert "not an actual mortgage product" in outcome.disclosure


def test_backtest_rejects_invalid_source_identity() -> None:
    with pytest.raises(ValueError, match="SHA-256"):
        run_historical_backtest(
            _terms(),
            _rate_plan(future_second_month=False),
            OverpaymentPlan(),
            (),
            original_inputs={},
            derived_inputs={},
            series_sha256="not-a-hash",
            source_verified=False,
            source_classifications=("observed",),
            mapping_assumption="monthly reset",
        )
