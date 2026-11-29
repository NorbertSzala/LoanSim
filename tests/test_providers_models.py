"""Rate-series provenance must survive local ingestion without invention."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from loansim.providers.models import RateKind, RateSeries, SeriesObservation


def test_rate_series_preserves_declared_source_and_distinct_observation_kinds() -> None:
    observed = SeriesObservation(
        date(2025, 6, 2), date(2025, 6, 3), Decimal("0.035"), RateKind.OBSERVED
    )
    preproduction = SeriesObservation(
        date(2025, 5, 29), date(2025, 6, 2), Decimal("0.034"), RateKind.PREPRODUCTION
    )
    series = RateSeries(
        "POLSTR 1M Stopa Składana",
        "1M",
        "Compounded one-month benchmark value",
        "User-provided CSV claiming GPW Benchmark origin",
        "a" * 64,
        datetime(2026, 11, 29, tzinfo=UTC),
        (preproduction, observed),
    )

    assert series.observations == (preproduction, observed)
    assert series.content_sha256 == "a" * 64
    assert series.source_verified is False
    assert preproduction.kind is RateKind.PREPRODUCTION
    assert observed.kind is RateKind.OBSERVED


@pytest.mark.parametrize(
    "observed_on,published_on,value",
    [
        (date(2025, 6, 3), date(2025, 6, 2), Decimal("0.03")),
        (date(2025, 6, 2), date(2025, 6, 3), 0.03),
        (date(2025, 6, 2), date(2025, 6, 3), Decimal("NaN")),
    ],
)
def test_observation_rejects_invalid_dates_and_non_decimal_rates(
    observed_on: date, published_on: date, value: Decimal | float
) -> None:
    with pytest.raises(ValueError):
        SeriesObservation(observed_on, published_on, value, RateKind.OBSERVED)  # type: ignore[arg-type]


def test_series_rejects_repeated_observation_version() -> None:
    point = SeriesObservation(
        date(2025, 6, 2), date(2025, 6, 3), Decimal("0.035"), RateKind.OBSERVED
    )
    with pytest.raises(ValueError, match="duplicate"):
        RateSeries(
            "POLSTR",
            "ON",
            "Overnight benchmark",
            "User CSV",
            "a" * 64,
            datetime(2026, 11, 29, tzinfo=UTC),
            (point, point),
        )


def test_series_requires_valid_hash_and_aware_import_time() -> None:
    point = SeriesObservation(
        date(2025, 6, 2), date(2025, 6, 3), Decimal("0.035"), RateKind.OBSERVED
    )
    for digest, imported_at in (
        ("not-a-sha256", datetime(2026, 11, 29, tzinfo=UTC)),
        ("a" * 64, datetime(2026, 11, 29)),
    ):
        with pytest.raises(ValueError):
            RateSeries("POLSTR", "ON", "Overnight", "User CSV", digest, imported_at, (point,))
