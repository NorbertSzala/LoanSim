"""Hypothetical fixed-rate and regular-extra grid using the core engine."""

from dataclasses import dataclass, replace
from decimal import Decimal, DecimalException

from loansim.core.amortization import simulate
from loansim.core.models import require_decimal, require_money
from loansim.core.rates import FixedRate
from loansim.data.codec import ScenarioSnapshot


@dataclass(frozen=True, slots=True)
class SensitivityCell:
    annual_rate: Decimal
    monthly_extra: Decimal
    interest: Decimal | None
    financing_cost: Decimal | None
    months: int | None
    reason: str | None


@dataclass(frozen=True, slots=True)
class SensitivityGrid:
    rates: tuple[Decimal, ...]
    monthly_extras: tuple[Decimal, ...]
    cells: tuple[tuple[SensitivityCell, ...], ...]
    assumption: str = "hypothetical fixed nominal annual rate"


def evaluate_sensitivity(
    snapshot: ScenarioSnapshot,
    *,
    rates: tuple[Decimal, ...],
    monthly_extras: tuple[Decimal, ...],
) -> SensitivityGrid:
    """Run each explicit hypothetical cell, retaining infeasibility reasons."""
    if not rates or not monthly_extras or len(rates) * len(monthly_extras) > 225:
        raise ValueError("sensitivity grid must contain 1 to 225 cells")
    if len(set(rates)) != len(rates) or len(set(monthly_extras)) != len(monthly_extras):
        raise ValueError("sensitivity axes contain duplicate values")
    for rate in rates:
        require_decimal(rate, "annual_rate")
        if rate < 0:
            raise ValueError("annual_rate must be nonnegative")
    for extra in monthly_extras:
        require_money(extra, "monthly_extra")
    rows: list[tuple[SensitivityCell, ...]] = []
    for rate in rates:
        cells = []
        for extra in monthly_extras:
            plan = replace(snapshot.overpayments, regular_amount=extra)
            try:
                result = simulate(
                    snapshot.terms,
                    FixedRate(rate, "sensitivity hypothesis"),
                    plan,
                    charges=snapshot.charges,
                )
            except ValueError as error:
                cells.append(SensitivityCell(rate, extra, None, None, None, str(error)))
            except DecimalException:
                cells.append(
                    SensitivityCell(rate, extra, None, None, None, "numeric range exceeded")
                )
            else:
                cells.append(
                    SensitivityCell(
                        rate,
                        extra,
                        result.total_interest,
                        result.financing_cost,
                        result.effective_months,
                        None,
                    )
                )
        rows.append(tuple(cells))
    return SensitivityGrid(rates, monthly_extras, tuple(rows))
