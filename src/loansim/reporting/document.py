"""Format-independent report document backed by validated saved results."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from loansim.analysis.comparison import (
    ScenarioProjection,
    assumption_differences,
    project_scenario,
)
from loansim.core.rates import PeriodicallyFixedRate, VariableRate
from loansim.data.codec import ScenarioSnapshot
from loansim.data.repository import SavedScenario

DIFFERENCE_LABELS = {
    "purchase_loan": "kwota kredytu",
    "start_date": "data uruchomienia",
    "term_months": "okres kredytu",
    "installment_type": "rodzaj rat",
    "currency": "waluta",
    "property_price": "cena nieruchomości",
    "down_payment": "wkład własny",
    "rate_plan": "plan stopy",
    "overpayments": "nadpłaty",
    "charges": "opłaty",
    "convention_id": "konwencja obliczeń",
    "engine_version": "wersja silnika",
}
NOTICE = (
    "Wyniki są szacunkową symulacją według opisanych założeń, nie ofertą kredytową. "
    "Mogą różnić się od harmonogramu banku. Uproszczony wskaźnik roczny "
    "nie jest ustawowym RRSO."
)


@dataclass(frozen=True, slots=True)
class ReportCase:
    name: str
    color: str
    snapshot: ScenarioSnapshot
    engine_version: str
    source_id: str | None = None
    created_at: str | None = None
    modified_at: str | None = None
    notes: str = ""

    @classmethod
    def from_saved(cls, saved: SavedScenario) -> "ReportCase":
        return cls(
            name=saved.name,
            color=saved.color,
            snapshot=saved.snapshot,
            engine_version=saved.engine_version,
            source_id=saved.id,
            created_at=saved.created_at,
            modified_at=saved.modified_at,
            notes=saved.notes,
        )


@dataclass(frozen=True, slots=True)
class ReportBinding:
    snapshot: ScenarioSnapshot
    source_id: str | None = None


ReportValue = str | Decimal | int | None


@dataclass(frozen=True, slots=True)
class ReportSection:
    title: str
    assumptions: tuple[str, ...]
    headings: tuple[str, ...]
    rows: tuple[tuple[ReportValue, ...], ...]
    bindings: tuple[ReportBinding, ...]

    def __post_init__(self) -> None:
        if not self.title.strip() or not self.headings or not self.bindings:
            raise ValueError("analysis section needs a title, columns and bindings")
        if any(len(row) != len(self.headings) for row in self.rows):
            raise ValueError("analysis section row width differs from its headings")


@dataclass(frozen=True, slots=True)
class ReportDocument:
    cases: tuple[ReportCase, ...]
    projections: tuple[ScenarioProjection, ...]
    comparison_differences: tuple[str, ...]
    generated_at: datetime
    sections: tuple[ReportSection, ...] = ()


def historical_rate_notes(case: ReportCase) -> tuple[tuple[int, str], ...]:
    """Describe typed historical observations without changing the stored rate path."""
    plan = case.snapshot.rate_plan
    variable = (
        plan
        if isinstance(plan, VariableRate)
        else (
            plan.follow_on
            if isinstance(plan, PeriodicallyFixedRate) and isinstance(plan.follow_on, VariableRate)
            else None
        )
    )
    if variable is None:
        return ()
    return tuple(
        (
            observation.period,
            f"indeks {variable.index_name} {observation.index_annual * 100:f}%; "
            f"marża {variable.margin * 100:f} p.p.; źródło {observation.source_name}; "
            f"obserwowano {observation.observed_on.isoformat()}; "
            f"opublikowano {observation.published_on.isoformat()}",
        )
        for observation in variable.observations
        if observation.kind == "historical"
        and observation.observed_on is not None
        and observation.published_on is not None
    )


def _same_financial_baseline(left: ScenarioSnapshot, right: ScenarioSnapshot) -> bool:
    return (
        left.terms == right.terms
        and left.rate_plan == right.rate_plan
        and left.overpayments == right.overpayments
        and left.charges == right.charges
        and left.result == right.result
    )


def _section_is_current(section: ReportSection, cases: tuple[ReportCase, ...]) -> bool:
    if len(section.bindings) != len(cases):
        return False
    if all(binding.source_id is not None for binding in section.bindings):
        by_id = {case.source_id: case for case in cases}
        return all(
            (case := by_id.get(binding.source_id)) is not None
            and _same_financial_baseline(binding.snapshot, case.snapshot)
            for binding in section.bindings
        )
    return len(cases) == 1 and all(
        binding.source_id is None and _same_financial_baseline(binding.snapshot, case.snapshot)
        for binding, case in zip(section.bindings, cases, strict=True)
    )


def build_report(
    cases: tuple[ReportCase, ...],
    generated_at: datetime,
    *,
    sections: tuple[ReportSection, ...] = (),
) -> ReportDocument:
    """Reconcile stored results before either exporter presents them."""
    if not cases:
        raise ValueError("report needs at least one scenario")
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise ValueError("report generation time must include a timezone")
    identifiers = [case.source_id for case in cases if case.source_id is not None]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("duplicate saved scenario in report")
    records = tuple(
        SavedScenario(
            id=case.source_id or f"current-{index}",
            name=case.name,
            color=case.color,
            created_at=case.created_at or generated_at.isoformat(),
            modified_at=case.modified_at or generated_at.isoformat(),
            notes=case.notes,
            engine_version=case.engine_version,
            snapshot=case.snapshot,
        )
        for index, case in enumerate(cases)
    )
    projections = tuple(project_scenario(record) for record in records)
    current_sections = tuple(section for section in sections if _section_is_current(section, cases))
    return ReportDocument(
        cases, projections, assumption_differences(records), generated_at, current_sections
    )
