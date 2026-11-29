"""Monthly historical selection must avoid stale or future information."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from loansim.core.rates import rate_schedule
from loansim.providers.models import RateKind, RateSeries, SeriesObservation
from loansim.providers.monthly import select_monthly_path


def _series(*points: SeriesObservation) -> RateSeries:
    return RateSeries(
        "TEST INDEX",
        "1M",
        "Fictional rate for mapping tests",
        "Synthetic test source",
        "a" * 64,
        datetime(2026, 11, 29, tzinfo=UTC),
        points,
    )


def test_monthly_selection_prefers_latest_observation_then_its_revision() -> None:
    series = _series(
        SeriesObservation(date(2025, 1, 2), date(2025, 1, 3), Decimal("0.03"), RateKind.OBSERVED),
        SeriesObservation(date(2025, 1, 2), date(2025, 1, 20), Decimal("0.04"), RateKind.OBSERVED),
        SeriesObservation(date(2025, 1, 10), date(2025, 1, 11), Decimal("0.05"), RateKind.OBSERVED),
        SeriesObservation(date(2025, 1, 10), date(2025, 1, 18), Decimal("0.06"), RateKind.OBSERVED),
    )

    selected = select_monthly_path(
        series,
        start_date=date(2025, 2, 1),
        term_months=1,
        margin=Decimal("0.02"),
        as_of_date=date(2025, 2, 1),
    )

    assert selected.selected_observations[0].observed_on == date(2025, 1, 10)
    assert selected.selected_observations[0].published_on == date(2025, 1, 18)
    assert selected.rate_plan.observations[0].index_annual == Decimal("0.06")
    assert "miesięczny reset" in selected.assumption
    assert rate_schedule(selected.rate_plan, 1, date(2025, 2, 1))[0].nominal_annual == Decimal(
        "0.08"
    )


def test_publication_on_period_start_is_not_used_as_advance_information() -> None:
    series = _series(
        SeriesObservation(date(2025, 1, 1), date(2025, 1, 1), Decimal("0.03"), RateKind.OBSERVED),
        SeriesObservation(date(2025, 1, 31), date(2025, 2, 1), Decimal("0.04"), RateKind.OBSERVED),
    )

    selected = select_monthly_path(
        series,
        start_date=date(2025, 2, 1),
        term_months=1,
        margin=Decimal("0"),
        as_of_date=date(2025, 2, 1),
    )

    assert selected.selected_observations[0].published_on == date(2025, 1, 1)


def test_monthly_selection_rejects_publication_older_than_31_days() -> None:
    series = _series(
        SeriesObservation(
            date(2024, 12, 31), date(2024, 12, 31), Decimal("0.03"), RateKind.OBSERVED
        ),
    )

    with pytest.raises(ValueError, match="2024-12-31"):
        select_monthly_path(
            series,
            start_date=date(2025, 2, 1),
            term_months=1,
            margin=Decimal("0"),
            as_of_date=date(2025, 2, 1),
        )


def test_monthly_selection_rejects_no_prior_publication() -> None:
    series = _series(
        SeriesObservation(date(2025, 2, 1), date(2025, 2, 2), Decimal("0.03"), RateKind.OBSERVED),
    )

    with pytest.raises(ValueError, match="2025-02-01"):
        select_monthly_path(
            series,
            start_date=date(2025, 2, 1),
            term_months=1,
            margin=Decimal("0"),
            as_of_date=date(2025, 2, 1),
        )


def test_monthly_selection_discloses_future_constant_rate_after_cutoff() -> None:
    series = _series(
        SeriesObservation(
            date(2024, 12, 31), date(2024, 12, 31), Decimal("0.03"), RateKind.OBSERVED
        ),
    )

    selected = select_monthly_path(
        series,
        start_date=date(2025, 1, 1),
        term_months=2,
        margin=Decimal("0.02"),
        as_of_date=date(2025, 1, 15),
    )

    assert len(selected.selected_observations) == 1
    assert [row.source_kind for row in rate_schedule(selected.rate_plan, 2, date(2025, 1, 1))] == [
        "historical",
        "constant_future",
    ]


def test_monthly_selection_refuses_synthetic_series_as_historical_input() -> None:
    series = _series(
        SeriesObservation(
            date(2024, 12, 31), date(2024, 12, 31), Decimal("0.03"), RateKind.SYNTHETIC
        ),
    )

    with pytest.raises(ValueError, match="synthetic"):
        select_monthly_path(
            series,
            start_date=date(2025, 1, 1),
            term_months=1,
            margin=Decimal("0"),
            as_of_date=date(2025, 1, 1),
        )
