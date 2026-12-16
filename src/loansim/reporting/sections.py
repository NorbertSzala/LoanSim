"""Present already executed Phase 4 analyses without rerunning financial models."""

import json
from dataclasses import asdict, is_dataclass
from decimal import ROUND_HALF_UP, Decimal, localcontext

from loansim.analysis.break_even import BreakEvenGrid
from loansim.analysis.optimization import SearchConstraints, SearchResult, SearchSpace
from loansim.analysis.risk import HouseholdInputs, RiskIndicator
from loansim.analysis.risk_comparison import RiskComparison
from loansim.analysis.risk_sensitivity import RiskSensitivityGrid
from loansim.analysis.sensitivity import SensitivityGrid
from loansim.analysis.stress import StressAdjustments, StressOutcome
from loansim.analysis.time_value import TimeValueResult
from loansim.data.codec import ScenarioSnapshot
from loansim.data.repository import SavedScenario
from loansim.reporting.document import ReportBinding, ReportSection


def _input_text(value: object) -> str:
    payload = asdict(value) if is_dataclass(value) and not isinstance(value, type) else value
    return json.dumps(payload, ensure_ascii=False, default=str)


def _indicator_text(indicator: RiskIndicator) -> str:
    if indicator.value is None:
        return f"N/D: {indicator.reason or 'brak danych'}"
    return f"{indicator.value} (miesiąc {indicator.period})"


def _time_value_percent(rate: Decimal) -> str:
    whole, _, fraction = format(rate * 100, "f").partition(".")
    return f"{whole}.{fraction.rstrip('0').ljust(2, '0')}%"


def _time_value_cent(value: Decimal) -> Decimal:
    with localcontext() as context:
        context.prec = max(50, len(value.as_tuple().digits) + 2, value.adjusted() + 3)
        context.rounding = ROUND_HALF_UP
        return value.quantize(Decimal("0.01"))


def _time_value_display(value: Decimal) -> Decimal | str:
    if abs(value) >= Decimal("1e15"):
        return f"≈{value:.11E}"
    return _time_value_cent(value)


def _time_value_money(value: Decimal) -> str:
    presented = _time_value_display(value)
    return f"{presented:.2f} PLN" if isinstance(presented, Decimal) else f"{presented} PLN"


def time_value_section(saved: SavedScenario, outcome: TimeValueResult) -> ReportSection:
    """Present an already computed net time-value analysis bound to its source."""
    if outcome.source_snapshot != saved.snapshot:
        raise ValueError("time-value analysis and saved scenario differ")
    if outcome.nominal_financing_cost != saved.snapshot.result.financing_cost:
        raise ValueError("time-value analysis and saved financing cost differ")
    initial = outcome.upfront_credit_outflow - outcome.net_loan_proceeds
    return ReportSection(
        "Wartość bieżąca i koszt po inflacji",
        (
            "Stałe stopy roczne efektywne wpisane przez użytkownika: inflacja "
            + _time_value_percent(outcome.inflation_annual)
            + "; dyskonto "
            + _time_value_percent(outcome.discount_annual)
            + ". Nie są prognozą ani obserwacją.",
            "Wartość netto przepływów kredytu w PLN okresu 0; bez wkładu własnego "
            "i kosztów nabycia. Okresy modelowe są równe miesiącowi, bez naliczania według dni.",
            "Wynik może być ujemny wskutek przyjętej wartości czasu; nie oznacza wypłaty od banku. "
            "Kwoty w wierszach zaokrąglono do groszy; suma prezentowanych wierszy może różnić "
            "się o grosz od sumy liczonej przed zaokrągleniem. Dla bardzo dużych kwot znak ≈ "
            "oznacza skrócony zapis naukowy; obliczenia zachowują pełną precyzję.",
            "Nominalny koszt finansowania przy stopie 0%: "
            + _time_value_money(outcome.nominal_financing_cost)
            + "; koszt po inflacji: "
            + _time_value_money(outcome.inflation_adjusted_cost)
            + "; wartość bieżąca: "
            + _time_value_money(outcome.present_value_cost)
            + ".",
        ),
        (
            "Miesiąc",
            "Przepływ kredytu (PLN)",
            "Po inflacji (PLN okresu 0)",
            "Po dyskoncie (PLN okresu 0)",
        ),
        (
            (
                0,
                _time_value_display(initial),
                _time_value_display(initial),
                _time_value_display(initial),
            ),
        )
        + tuple(
            (
                row.period,
                _time_value_display(row.credit_cash_outflow),
                _time_value_display(row.inflation_adjusted_outflow),
                _time_value_display(row.discounted_outflow),
            )
            for row in outcome.rows
        ),
        (ReportBinding(saved.snapshot, saved.id),),
    )


def stress_section(
    snapshot: ScenarioSnapshot,
    household: HouseholdInputs,
    adjustments: StressAdjustments,
    outcome: StressOutcome,
) -> ReportSection:
    risk = outcome.risk
    return ReportSection(
        "Ryzyko i stres",
        (
            "Hipotetyczna zmiana parametrów; wynik nie jest prognozą.",
            "Założenia gospodarstwa (PLN): " + _input_text(household),
            "Zmiany scenariusza: " + _input_text(adjustments),
            "Maksymalne obciążenie obejmuje ratę i obowiązkowe opłaty kredytowe. "
            "Wskaźniki pozostają oddzielne; brak łącznej oceny bezpieczeństwa.",
            f"Koszt finansowania po stresie: {outcome.stressed.financing_cost:.2f} PLN; "
            f"zmiana względem bazy: {outcome.financing_cost_difference:+.2f} PLN; "
            "zmiana maksymalnego obowiązkowego obciążenia: "
            f"{outcome.maximum_mandatory_burden_difference:+.2f} PLN.",
            "Podsumowanie ryzyka: maks. obciążenie "
            + _indicator_text(risk.maximum_mandatory)
            + "; maks. obciążenie/dochód "
            + _indicator_text(risk.maximum_income_ratio)
            + "; maks. przekroczenie budżetu "
            + _indicator_text(risk.maximum_budget_excess)
            + "; min. pokrycie rezerwami "
            + _indicator_text(risk.minimum_reserve_months),
        ),
        (
            "Miesiąc",
            "Obciążenie (PLN)",
            "Wypływ (PLN)",
            "Dochód (PLN)",
            "Obciążenie / dochód (ułamek)",
            "Przekroczenie (PLN)",
            "Rezerwy (mies.)",
        ),
        tuple(
            (
                month.period,
                month.mandatory_with_charges,
                month.actual_outflow,
                month.income,
                month.income_ratio,
                month.budget_excess,
                month.reserve_months,
            )
            for month in risk.months
        ),
        (ReportBinding(snapshot),),
    )


def sensitivity_section(saved: SavedScenario, grid: SensitivityGrid) -> ReportSection:
    return ReportSection(
        "Wrażliwość kosztu",
        (
            "Hipotetyczna stała stopa nominalna i regularna nadpłata; bez prognozy zmian rynku.",
            "Stopy: " + ", ".join(str(value) for value in grid.rates),
            "Nadpłaty miesięczne (PLN): " + ", ".join(str(value) for value in grid.monthly_extras),
        ),
        (
            "Stopa roczna (ułamek)",
            "Nadpłata (PLN)",
            "Odsetki (PLN)",
            "Koszt (PLN)",
            "Miesiące",
            "Powód N/D",
        ),
        tuple(
            (
                cell.annual_rate,
                cell.monthly_extra,
                cell.interest,
                cell.financing_cost,
                cell.months,
                cell.reason,
            )
            for row in grid.cells
            for cell in row
        ),
        (ReportBinding(saved.snapshot, saved.id),),
    )


def risk_sensitivity_section(
    snapshot: ScenarioSnapshot, request_inputs: object, grid: RiskSensitivityGrid
) -> ReportSection:
    return ReportSection(
        "Wrażliwość ryzyka",
        (
            "Hipotetyczna dwuwymiarowa ścieżka stopy; wskaźniki ryzyka pozostają oddzielne.",
            "Pełne parametry i osie: " + _input_text(request_inputs),
        ),
        (
            "Stopa 1 (ułamek)",
            "Stopa 2 (ułamek)",
            "Maks. obciążenie (PLN)",
            "Maks. relacja do dochodu (ułamek)",
            "Maks. przekroczenie (PLN)",
            "Min. rezerwy (mies.)",
            "Powód N/D",
        ),
        tuple(
            (
                cell.first_value,
                cell.second_value,
                cell.maximum_mandatory.value,
                cell.maximum_income_ratio.value,
                cell.maximum_budget_excess.value,
                cell.minimum_reserve_months.value,
                cell.reason,
            )
            for row in grid.cells
            for cell in row
        ),
        (ReportBinding(snapshot),),
    )


def optimization_section(
    snapshot: ScenarioSnapshot,
    space: SearchSpace,
    limits: SearchConstraints,
    result: SearchResult,
) -> ReportSection:
    frontier = frozenset(result.pareto_ids)
    cheapest = frozenset(result.cheapest_within_down_payment_ids)
    return ReportSection(
        "Optymalizacja wariantów",
        (
            "Przeszukanie jawnych osi. Minimalizowane osobno: koszt finansowania, "
            "gotówka na start i maksymalna obowiązkowa rata z opłatami; "
            "front Pareto nie wybiera jednego kredytu.",
            "Osie: " + _input_text(space),
            "Ograniczenia (PLN): " + _input_text(limits),
            f"Ocenione kombinacje: {result.combination_count}; "
            f"front Pareto: {len(frontier)}; "
            f"najtańsze w grupie wkładu: {len(cheapest)}.",
        ),
        (
            "Wariant i założenia",
            "Koszt (PLN)",
            "Gotówka (PLN)",
            "Maks. rata (PLN)",
            "Maks. wypływ (PLN)",
            "Miesiące",
            "Status",
        ),
        tuple(
            (
                f"{candidate.key}: wkład {candidate.down_payment}; "
                f"okres {candidate.term_months}; raty {candidate.installment_type.value}; "
                f"nadpłata {candidate.monthly_extra}; stopa {candidate.rate_plan}",
                candidate.financing_cost,
                candidate.initial_cash,
                candidate.max_mandatory,
                candidate.max_monthly_outflow,
                candidate.effective_months,
                candidate.infeasible_reason
                or ", ".join(
                    label
                    for condition, label in (
                        (candidate.key in frontier, "Pareto"),
                        (candidate.key in cheapest, "najtańszy w grupie wkładu"),
                        (candidate.conditional, "warunkowy dla ścieżki stopy"),
                    )
                    if condition
                )
                or "wykonalny",
            )
            for candidate in result.candidates
        ),
        (ReportBinding(snapshot),),
    )


def risk_comparison_section(
    saved: tuple[SavedScenario, ...], household: HouseholdInputs, comparison: RiskComparison
) -> ReportSection:
    if comparison.scenario_ids != tuple(record.id for record in saved):
        raise ValueError("risk comparison and report selection differ")
    return ReportSection(
        "Porównanie ryzyka",
        (
            "Te same założenia gospodarstwa zastosowano do wszystkich zapisanych scenariuszy. "
            "Wskaźniki pozostają oddzielne; brak łącznej rekomendacji.",
            "Założenia gospodarstwa (PLN): " + _input_text(household),
            "Powody braku porównywalności: " + (", ".join(comparison.mismatch_reasons) or "brak"),
        ),
        (
            "Scenariusz",
            "Maks. obciążenie (PLN)",
            "Maks. relacja do dochodu (ułamek)",
            "Maks. przekroczenie (PLN)",
            "Min. rezerwy (mies.)",
        ),
        tuple(
            (
                record.name,
                _indicator_text(summary.maximum_mandatory),
                _indicator_text(summary.maximum_income_ratio),
                _indicator_text(summary.maximum_budget_excess),
                _indicator_text(summary.minimum_reserve_months),
            )
            for record, summary in zip(saved, comparison.summaries, strict=True)
        ),
        tuple(ReportBinding(record.snapshot, record.id) for record in saved),
    )


def break_even_section(
    saved: tuple[SavedScenario, SavedScenario], request_inputs: object, grid: BreakEvenGrid
) -> ReportSection:
    return ReportSection(
        "Próg opłacalności",
        (
            "Hipotetyczna dwuwymiarowa ścieżka stopy. Różnica kosztu = "
            "koszt zmienny minus koszt stały; przecięcia są przedziałami próbek.",
            "Parametry i osie: " + _input_text(request_inputs),
            f"Koszt planu stałego: {grid.fixed_cost:.2f} PLN.",
        ),
        (
            "Stopa 1 (ułamek)",
            "Stopa 2 (ułamek)",
            "Różnica (PLN)",
            "Przewaga",
            "Blisko",
            "Powód N/D",
        ),
        tuple(
            (
                cell.first_value,
                cell.second_value,
                cell.difference,
                cell.advantage,
                "tak" if cell.near_equal else "nie",
                cell.reason,
            )
            for row in grid.cells
            for cell in row
        ),
        tuple(ReportBinding(record.snapshot, record.id) for record in saved),
    )
