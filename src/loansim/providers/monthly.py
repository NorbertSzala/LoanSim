"""Map dated source observations into the approved monthly reset scenario."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from loansim.core.models import require_decimal
from loansim.core.rates import RateObservation, VariableRate, monthly_date
from loansim.providers.models import RateKind, RateSeries, SeriesObservation

_HISTORICAL_KINDS = frozenset(
    (RateKind.OBSERVED, RateKind.PREPRODUCTION, RateKind.RECONSTRUCTED, RateKind.PROXY)
)


@dataclass(frozen=True, slots=True)
class MonthlyRatePath:
    rate_plan: VariableRate
    selected_observations: tuple[SeriesObservation, ...]
    series_sha256: str
    source_verified: bool
    assumption: str = (
        "Najnowsza data obserwacji opublikowana przed początkiem każdego miesiąca, "
        "z ostatnią dostępną korektą; miesięczny reset, bez reguł konkretnej umowy 3M/6M; "
        "publikacja nie starsza niż 31 dni"
    )


def select_monthly_path(
    series: RateSeries,
    *,
    start_date: date,
    term_months: int,
    margin: Decimal,
    as_of_date: date,
) -> MonthlyRatePath:
    """Select only available history; leave later periods to labeled core carry-forward."""
    if not isinstance(series, RateSeries):
        raise ValueError("rate series is invalid")
    if (
        type(start_date) is not date
        or type(as_of_date) is not date
        or as_of_date < start_date
        or type(term_months) is not int
        or term_months < 1
    ):
        raise ValueError("historical month range is invalid")
    require_decimal(margin, "margin")
    if any(point.kind not in _HISTORICAL_KINDS for point in series.observations):
        raise ValueError("synthetic or forecast observations cannot establish historical rates")
    selected: list[SeriesObservation] = []
    core_points: list[RateObservation] = []
    for period in range(1, term_months + 1):
        period_start = monthly_date(start_date, period - 1)
        if period_start > as_of_date:
            break
        eligible = (
            point
            for point in series.observations
            if point.published_on is not None and point.published_on < period_start
        )
        point = max(
            eligible,
            key=lambda item: (item.observed_on, item.published_on or date.min),
            default=None,
        )
        if point is None or point.published_on is None:
            raise ValueError(f"no rate published before model month {period_start.isoformat()}")
        if (period_start - point.published_on).days > 31:
            raise ValueError(
                f"rate published on {point.published_on.isoformat()} is older than 31 days "
                f"at model month {period_start.isoformat()}"
            )
        selected.append(point)
        trust = "verified source" if series.source_verified else "user-supplied unverified source"
        source_label = (
            f"{series.source_name} ({point.kind.value}; {trust}; SHA-256 {series.content_sha256})"
        )
        core_points.append(
            RateObservation(
                period,
                point.annual_fraction,
                "historical",
                source_label,
                published_on=point.published_on,
                observed_on=point.observed_on,
            )
        )
    if not core_points:
        raise ValueError("historical start has no model month at the as-of date")
    rate_plan = VariableRate(
        f"{series.index_name} [{series.tenor}]", margin, tuple(core_points), as_of_date
    )
    return MonthlyRatePath(
        rate_plan, tuple(selected), series.content_sha256, series.source_verified
    )
