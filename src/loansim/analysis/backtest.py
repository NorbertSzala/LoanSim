"""Assumption-based historical simulations using the existing financial engine."""

from dataclasses import dataclass
from string import hexdigits

from loansim.core.amortization import simulate
from loansim.core.models import Charge, LoanTerms, OverpaymentPlan
from loansim.core.rates import VariableRate
from loansim.data.codec import ScenarioSnapshot


@dataclass(frozen=True, slots=True)
class BacktestOutcome:
    snapshot: ScenarioSnapshot
    historical_months: int
    future_constant_months: int
    disclosure: str


def run_historical_backtest(
    terms: LoanTerms,
    rate_plan: VariableRate,
    overpayments: OverpaymentPlan,
    charges: tuple[Charge, ...],
    *,
    original_inputs: dict[str, object],
    derived_inputs: dict[str, object],
    series_sha256: str,
    source_verified: bool,
    source_classifications: tuple[str, ...],
    mapping_assumption: str,
) -> BacktestOutcome:
    """Simulate user terms against a dated monthly series and retain its identity."""
    if (
        type(series_sha256) is not str
        or len(series_sha256) != 64
        or any(char not in hexdigits.lower() for char in series_sha256)
    ):
        raise ValueError("historical series SHA-256 is invalid")
    if (
        type(source_verified) is not bool
        or not isinstance(source_classifications, tuple)
        or not source_classifications
        or any(not isinstance(kind, str) or not kind.strip() for kind in source_classifications)
        or not mapping_assumption.strip()
    ):
        raise ValueError("historical source or mapping assumption is invalid")
    if not isinstance(original_inputs, dict) or not isinstance(derived_inputs, dict):
        raise ValueError("scenario input provenance is invalid")

    result = simulate(terms, rate_plan, overpayments, charges=charges)
    historical_months = sum(row.rate_source_kind == "historical" for row in result.rows)
    future_constant_months = sum(row.rate_source_kind == "constant_future" for row in result.rows)
    if historical_months == 0 or historical_months + future_constant_months != len(result.rows):
        raise ValueError("backtest requires a historical monthly path")
    provenance = dict(original_inputs)
    provenance["historical_series_sha256"] = series_sha256
    provenance["historical_backtest"] = {
        "source_verified": source_verified,
        "source_classifications": sorted(set(source_classifications)),
        "mapping_assumption": mapping_assumption,
        "as_of_date": rate_plan.as_of_date.isoformat(),
        "historical_months": historical_months,
        "future_constant_months": future_constant_months,
    }
    snapshot = ScenarioSnapshot(
        provenance,
        dict(derived_inputs),
        terms,
        rate_plan,
        overpayments,
        charges,
        result,
    )
    disclosure = (
        "Historical backtest is a simulation under user-supplied loan, margin, charge, and "
        "monthly reset assumptions; it is not an actual mortgage product. "
        "The source series may be unverified; future months use a labeled constant-rate scenario."
    )
    return BacktestOutcome(snapshot, historical_months, future_constant_months, disclosure)
