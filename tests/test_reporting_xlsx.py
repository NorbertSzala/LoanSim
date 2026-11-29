"""XLSX artifact contracts against hand-checked mortgage values."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO
from zipfile import ZipFile

import pytest
from openpyxl import load_workbook

from loansim.core.amortization import simulate
from loansim.core.models import InstallmentType, LoanTerms, OverpaymentPlan
from loansim.core.rates import FixedRate, RateObservation, VariableRate
from loansim.data.codec import ScenarioSnapshot
from loansim.data.repository import SavedScenario
from loansim.reporting.document import (
    ReportBinding,
    ReportCase,
    ReportDocument,
    ReportSection,
    build_report,
)
from loansim.reporting.xlsx import render_xlsx
from test_data_codec import sample_snapshot

NOTICE = (
    "Wyniki są szacunkową symulacją według opisanych założeń, nie ofertą kredytową. "
    "Mogą różnić się od harmonogramu banku. Uproszczony wskaźnik roczny "
    "nie jest ustawowym RRSO."
)


def _document(name: str = "Łódź - mieszkanie") -> ReportDocument:
    saved = SavedScenario(
        "scenario-1",
        name,
        "#3355AA",
        "2026-11-20T08:00:00+00:00",
        "2026-11-21T09:00:00+00:00",
        "Note",
        "0.1.0",
        sample_snapshot(),
    )
    return build_report((ReportCase.from_saved(saved),), datetime(2026, 11, 22, tzinfo=UTC))


def test_xlsx_has_complete_typed_schedule_disclosure_provenance_and_charts() -> None:
    payload = render_xlsx(_document())
    workbook = load_workbook(BytesIO(payload))

    assert workbook.sheetnames == ["Podsumowanie", "Założenia", "Harmonogram 1"]
    overview = workbook["Podsumowanie"]
    assert overview["A1"].value == "LoanSim - raport kredytowy"
    assert overview["A4"].value == NOTICE
    assert overview["A7"].value == "Łódź - mieszkanie"
    assert Decimal(str(overview["B7"].value)) == Decimal("1000.00")
    assert Decimal(str(overview["C7"].value)) == Decimal("15.02")
    assert Decimal(str(overview["E7"].value)) == Decimal("15.02")
    assumptions = workbook["Założenia"]
    cells = [str(cell.value) for row in assumptions for cell in row if cell.value is not None]
    assert "monthly-nominal-12-half-up-v1" in cells
    assert "0.1.0" in cells
    assert "scenario-1" in cells
    schedule = workbook["Harmonogram 1"]
    assert schedule["A5"].value == 1
    assert schedule["A6"].value == 2
    assert schedule["A7"].value is None
    assert schedule["B5"].value.date() == date(2026, 2, 28)
    assert Decimal(str(schedule["C5"].value)) == Decimal("0.12")
    assert Decimal(str(schedule["D5"].value)) == Decimal("1000.00")
    assert Decimal(str(schedule["E5"].value)) == Decimal("10.00")
    assert Decimal(str(schedule["G5"].value)) == Decimal("507.51")
    assert Decimal(str(schedule["L5"].value)) == Decimal("502.49")
    assert Decimal(str(schedule["L6"].value)) == Decimal("0.00")
    assert schedule["B5"].number_format == "yyyy-mm-dd"
    assert "PLN" in schedule["G5"].number_format
    with ZipFile(BytesIO(payload)) as archive:
        charts = [name for name in archive.namelist() if name.startswith("xl/charts/chart")]
    assert len(charts) == 2


def test_xlsx_lists_historical_rate_dates_as_readable_assumptions() -> None:
    terms = LoanTerms(Decimal("1000.00"), 2, date(2026, 1, 31), InstallmentType.ANNUITY)
    rate = VariableRate(
        "INDEX",
        Decimal("0.01"),
        (
            RateObservation(
                1,
                Decimal("0.03"),
                "historical",
                "Rejestr A",
                published_on=date(2026, 1, 15),
                observed_on=date(2026, 1, 1),
            ),
            RateObservation(
                2,
                Decimal("0.04"),
                "historical",
                "Rejestr B",
                published_on=date(2026, 2, 15),
                observed_on=date(2026, 2, 1),
            ),
        ),
        date(2026, 3, 1),
    )
    snapshot = ScenarioSnapshot(
        {
            "historical_series_sha256": "a" * 64,
            "historical_backtest": {
                "source_verified": False,
                "source_classifications": ["observed"],
                "mapping_assumption": "Monthly reset; 31-day limit",
                "as_of_date": "2026-03-01",
                "historical_months": 2,
                "future_constant_months": 0,
            },
        },
        {},
        terms,
        rate,
        OverpaymentPlan(),
        (),
        simulate(terms, rate),
    )
    report = build_report(
        (ReportCase("Historyczny", "#3355AA", snapshot, "0.1.0"),),
        datetime(2026, 11, 29, tzinfo=UTC),
    )

    sheet = load_workbook(BytesIO(render_xlsx(report)))["Założenia"]
    entries = {
        str(sheet.cell(row, 1).value): str(sheet.cell(row, 2).value)
        for row in range(1, sheet.max_row + 1)
    }

    assert entries["Wersja szeregu CSV SHA-256"] == "a" * 64
    assert entries["Klasyfikacja wartości"] == "observed"
    assert "Monthly reset; 31-day limit" in entries["Założenie backtestu"]

    assert (
        "Rejestr A; obserwowano 2026-01-01; opublikowano 2026-01-15"
        in entries["Obserwacja stopy 1"]
    )
    assert (
        "Rejestr B; obserwowano 2026-02-01; opublikowano 2026-02-15"
        in entries["Obserwacja stopy 2"]
    )


@pytest.mark.parametrize("name", ('=HYPERLINK("x","click")', "+SUM(1,2)", "-SUM(1,2)", "@SUM(1,2)"))
def test_xlsx_keeps_user_supplied_formula_like_name_as_text(name: str) -> None:
    workbook = load_workbook(BytesIO(render_xlsx(_document(name))))

    assert workbook["Podsumowanie"]["A7"].value == name
    assert workbook["Podsumowanie"]["A7"].data_type == "s"
    assert not any(cell.data_type == "f" for sheet in workbook for row in sheet for cell in row)


def test_xlsx_comparison_table_discloses_changed_rate_assumption() -> None:
    from loansim.core.amortization import simulate
    from loansim.core.rates import FixedRate

    first = _document().cases[0]
    zero_rate = FixedRate(Decimal("0.00"), "alternative")
    second = replace(
        first,
        name="Drugi scenariusz",
        source_id="scenario-2",
        snapshot=replace(
            first.snapshot,
            rate_plan=zero_rate,
            result=simulate(first.snapshot.terms, zero_rate),
        ),
    )
    document = build_report((first, second), datetime(2026, 11, 22, tzinfo=UTC))

    payload = render_xlsx(document)
    workbook = load_workbook(BytesIO(payload))

    assert workbook["Podsumowanie"]["A8"].value == "Drugi scenariusz"
    assert Decimal(str(workbook["Podsumowanie"]["E8"].value)) == Decimal("0.00")
    assert "plan stopy" in str(workbook["Podsumowanie"]["A10"].value)
    assert "Harmonogram 2" in workbook.sheetnames


def test_xlsx_analysis_section_is_typed_and_formula_safe() -> None:
    document = _document()
    section = ReportSection(
        "Ryzyko i stres",
        ("Dochód netto: 5000 PLN",),
        ("Wskaźnik", "Wartość"),
        (("=INJECT()", Decimal("507.51")),),
        (ReportBinding(document.cases[0].snapshot, "scenario-1"),),
    )
    document = build_report(document.cases, document.generated_at, sections=(section,))

    workbook = load_workbook(BytesIO(render_xlsx(document)))
    sheet = workbook["Analiza 1"]
    assert sheet["A1"].value == "Ryzyko i stres"
    assert sheet["A2"].value == "Dochód netto: 5000 PLN"
    assert sheet["A4"].value == "Wskaźnik"
    assert sheet["A5"].value == "=INJECT()"
    assert sheet["A5"].data_type == "s"
    assert Decimal(str(sheet["B5"].value)) == Decimal("507.51")


def test_xlsx_analysis_fraction_keeps_visible_small_rate_precision() -> None:
    document = _document()
    section = ReportSection(
        "Wrażliwość",
        ("Hipotetyczna stopa",),
        ("Wariant", "Stopa roczna (ułamek)"),
        (("mała stopa", Decimal("0.001234")),),
        (ReportBinding(document.cases[0].snapshot, "scenario-1"),),
    )
    document = build_report(document.cases, document.generated_at, sections=(section,))

    sheet = load_workbook(BytesIO(render_xlsx(document)))["Analiza 1"]

    assert Decimal(str(sheet["B5"].value)) == Decimal("0.001234")
    assert sheet["B5"].number_format == "0.0000########"


def test_xlsx_keeps_large_amounts_exact_as_marked_text_and_charts_visual_only() -> None:
    principal = Decimal("999999999999999.99")
    terms = LoanTerms(principal, 1, date(2026, 1, 31), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("1.19"), "manual")
    plan = OverpaymentPlan()
    snapshot = ScenarioSnapshot({}, {}, terms, rate, plan, (), simulate(terms, rate, plan))
    document = build_report(
        (ReportCase("Large case", "#3355AA", snapshot, "0.1.0"),),
        datetime(2026, 11, 27, tzinfo=UTC),
    )

    payload = render_xlsx(document)
    workbook = load_workbook(BytesIO(payload))
    summary = workbook["Podsumowanie"]
    schedule = workbook["Harmonogram 1"]

    assert summary["B7"].value == "999999999999999.99"
    assert summary["B7"].data_type == "s"
    assert summary["B7"].number_format == "@"
    assert "dokładny tekst" in str(summary["A5"].value)
    assert schedule["D5"].value == "999999999999999.99"
    assert schedule["G5"].value == "1099166666666666.66"
    assert schedule["Q3"].value == "99166666666666.67"
    assert schedule["Q3"].data_type == "s"
    assert "przybliżenie" in str(schedule["S4"].value)
    assert isinstance(schedule["S5"].value, int | float)
    assert isinstance(schedule["T3"].value, int | float)
    with ZipFile(BytesIO(payload)) as archive:
        charts = [name for name in archive.namelist() if name.startswith("xl/charts/chart")]
    assert len(charts) == 2

    small_terms = replace(terms, purchase_loan=Decimal("9999999999999.99"))
    small_snapshot = replace(snapshot, terms=small_terms, result=simulate(small_terms, rate, plan))
    small_document = build_report(
        (ReportCase("Within limit", "#3355AA", small_snapshot, "0.1.0"),),
        datetime(2026, 11, 27, tzinfo=UTC),
    )
    smaller = load_workbook(BytesIO(render_xlsx(small_document)))
    assert smaller["Podsumowanie"]["B7"].data_type == "n"


def test_xlsx_preserves_every_summary_and_schedule_amount_at_eighteen_digits() -> None:
    terms = LoanTerms(
        Decimal("999999999999999999.99"), 1, date(2026, 1, 31), InstallmentType.ANNUITY
    )
    rate = FixedRate(Decimal("0.12"), "manual")
    plan = OverpaymentPlan()
    snapshot = ScenarioSnapshot({}, {}, terms, rate, plan, (), simulate(terms, rate, plan))
    document = build_report(
        (ReportCase("Large case", "#3355AA", snapshot, "0.1.0"),),
        datetime(2026, 11, 29, tzinfo=UTC),
    )
    workbook = load_workbook(BytesIO(render_xlsx(document)))
    summary = workbook["Podsumowanie"]
    schedule = workbook["Harmonogram 1"]
    result = snapshot.result
    row = result.rows[0]
    summary_values = (
        result.initial_debt,
        result.total_interest,
        result.total_financing_charges,
        result.financing_cost,
        result.total_lender_repayments,
        result.total_cash_outflow,
    )
    schedule_values = (
        row.opening_balance,
        row.interest,
        row.mandatory_principal,
        row.mandatory_payment,
        row.requested_extra,
        row.applied_extra,
        row.charge_outflow,
        row.actual_cash_outflow,
        row.closing_balance,
    )
    for column, expected in enumerate(summary_values, start=2):
        cell = summary.cell(7, column)
        assert Decimal(str(cell.value)) == expected
        if len(expected.normalize().as_tuple().digits) > 15:
            assert cell.data_type == "s"
            assert cell.comment is not None
    for column, expected in enumerate(schedule_values, start=4):
        cell = schedule.cell(5, column)
        assert Decimal(str(cell.value)) == expected
        if len(expected.normalize().as_tuple().digits) > 15:
            assert cell.data_type == "s"
            assert cell.comment is not None
    assert "dokładny tekst" in str(summary["A5"].value)
    assert "przybliżenie" in str(schedule["S4"].value)
