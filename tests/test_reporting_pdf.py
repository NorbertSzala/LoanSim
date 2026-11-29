"""PDF report content and pagination against hand-checked mortgage cases."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO

import pytest
from pypdf import PageObject, PdfReader
from reportlab.pdfbase import pdfmetrics

from loansim.core.amortization import simulate
from loansim.core.models import ExtraPayment, InstallmentType, LoanTerms, OverpaymentPlan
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
from loansim.reporting.pdf import FONT_NAME, render_pdf
from test_data_codec import sample_snapshot

NOTICE = (
    "Wyniki są szacunkową symulacją według opisanych założeń, nie ofertą kredytową. "
    "Mogą różnić się od harmonogramu banku. Uproszczony wskaźnik roczny "
    "nie jest ustawowym RRSO."
)


def _document(snapshot: ScenarioSnapshot) -> ReportDocument:
    saved = SavedScenario(
        "scenario-1",
        "Łódź - mieszkanie",
        "#3355AA",
        "2026-11-20T08:00:00+00:00",
        "2026-11-21T09:00:00+00:00",
        "Zażółć gęślą jaźń",
        "0.1.0",
        snapshot,
    )
    return build_report((ReportCase.from_saved(saved),), datetime(2026, 11, 22, tzinfo=UTC))


def _text(payload: bytes) -> str:
    return " ".join(
        " ".join(page.extract_text().split()) for page in PdfReader(BytesIO(payload)).pages
    )


def _spans(page: PageObject) -> list[tuple[str, float, float, float]]:
    spans: list[tuple[str, float, float, float]] = []

    def collect(
        value: str,
        current_matrix: list[float],
        text_matrix: list[float],
        _font: object,
        font_size: float,
    ) -> None:
        if value.strip():
            spans.append(
                (
                    value.strip(),
                    current_matrix[4] + text_matrix[4],
                    current_matrix[5] + text_matrix[5],
                    pdfmetrics.stringWidth(value.strip(), FONT_NAME, font_size),
                )
            )

    page.extract_text(visitor_text=collect)
    return spans


@pytest.mark.parametrize(
    "principal",
    ("999999999999999.99", "999999999999999999.99", "123456789012345678901.23"),
)
def test_pdf_summary_keeps_each_large_result_complete_inside_its_column(principal: str) -> None:
    terms = LoanTerms(Decimal(principal), 1, date(2026, 1, 31), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0.12"), "manual")
    plan = OverpaymentPlan()
    snapshot = ScenarioSnapshot({}, {}, terms, rate, plan, (), simulate(terms, rate, plan))
    page = PdfReader(BytesIO(render_pdf(_document(snapshot)))).pages[0]
    spans = _spans(page)
    headings = (
        "Scenariusz",
        "Dług (PLN)",
        "Odsetki (PLN)",
        "Opłaty (PLN)",
        "Koszt finans. (PLN)",
        "Spłaty (PLN)",
        "Gotówka (PLN)",
        "Miesiące",
    )
    header = [next(span for span in spans if span[0] == heading) for heading in headings]
    top = header[0][2]
    bottom = next(
        y for value, _x, y, _width in spans if value.startswith("Koszt finansowania obejmuje")
    )
    bounds = [item[1] - 4 for item in header] + [float(page.mediabox.width) - 34]
    expected = (
        f"{snapshot.result.initial_debt:.2f}",
        f"{snapshot.result.total_interest:.2f}",
        f"{snapshot.result.total_financing_charges:.2f}",
        f"{snapshot.result.financing_cost:.2f}",
        f"{snapshot.result.total_lender_repayments:.2f}",
        f"{snapshot.result.total_cash_outflow:.2f}",
        str(snapshot.result.effective_months),
    )
    for column, amount in enumerate(expected, start=1):
        pieces = [
            span
            for span in spans
            if bounds[column] <= span[1] < bounds[column + 1] and bottom < span[2] < top - 3
        ]
        assert "".join(piece[0] for piece in sorted(pieces, key=lambda piece: -piece[2])) == amount
        assert all(x + width <= bounds[column + 1] - 2 for _text, x, _y, width in pieces)


def test_pdf_contains_polish_disclosure_provenance_charts_and_complete_two_month_schedule() -> None:
    payload = render_pdf(_document(sample_snapshot()))
    reader = PdfReader(BytesIO(payload))
    content = _text(payload)

    assert payload.startswith(b"%PDF-")
    assert len(reader.pages) >= 2
    assert NOTICE in content
    assert "Łódź - mieszkanie" in content
    assert "Zażółć gęślą jaźń" in content
    assert "monthly-nominal-12-half-up-v1" in content
    assert "Saldo kredytu" in content
    assert "Koszt finansowania" in content
    assert "2026-02-28" in content
    assert "2026-03-31" in content
    assert "507.51" in content
    assert "15.02" in content


def test_pdf_shows_historical_observation_and_publication_dates() -> None:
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

    content = _text(render_pdf(_document(snapshot)))

    assert "Rejestr A; obserwowano 2026-01-01; opublikowano 2026-01-15" in content
    assert "Rejestr B; obserwowano 2026-02-01; opublikowano 2026-02-15" in content
    assert f"Wersja szeregu CSV SHA-256: {'a' * 64}" in content
    assert "Klasyfikacja wartości: observed" in content
    assert "Monthly reset; 31-day limit" in content


def test_pdf_repeats_schedule_header_and_keeps_last_month_on_long_schedule() -> None:
    terms = LoanTerms(Decimal("100000.00"), 60, date(2026, 1, 31), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0.12"), "manual")
    plan = OverpaymentPlan()
    snapshot = ScenarioSnapshot({}, {}, terms, rate, plan, (), simulate(terms, rate, plan))

    reader = PdfReader(BytesIO(render_pdf(_document(snapshot))))
    page_texts = [" ".join(page.extract_text().split()) for page in reader.pages]

    assert len(page_texts) >= 3
    assert "Metoda i ograniczenia" in page_texts[1]
    assert "Data płatności" in page_texts[1]
    assert sum("Data płatności" in text for text in page_texts) >= 2
    content = " ".join(page_texts)
    assert all(row.payment_date.isoformat() in content for row in snapshot.result.rows)
    assert "2031-01-31" in content
    assert "100000.00" in content


def test_pdf_comparison_has_both_scenarios_and_complete_schedules() -> None:
    from loansim.core.rates import FixedRate

    first = _document(sample_snapshot()).cases[0]
    other_rate = FixedRate(Decimal("0.00"), "alternative")
    other = replace(
        first,
        name="Drugi scenariusz",
        source_id="scenario-2",
        snapshot=replace(
            first.snapshot,
            rate_plan=other_rate,
            result=simulate(first.snapshot.terms, other_rate),
        ),
    )
    document = build_report((first, other), datetime(2026, 11, 22, tzinfo=UTC))

    content = _text(render_pdf(document))
    assert "Różne założenia: plan stopy" in content
    assert "Łódź - mieszkanie" in content
    assert "Drugi scenariusz" in content
    assert content.count("Harmonogram:") == 2
    assert content.count("Data płatności") == 2


def test_pdf_includes_current_analysis_with_assumptions_and_values() -> None:
    document = _document(sample_snapshot())
    section = ReportSection(
        "Ryzyko i stres",
        ("Dochód netto: 5000 PLN",),
        ("Wskaźnik", "Wartość"),
        (("Maks. obciążenie", Decimal("507.51")),),
        (ReportBinding(document.cases[0].snapshot, "scenario-1"),),
    )
    document = build_report(document.cases, document.generated_at, sections=(section,))

    content = _text(render_pdf(document))
    assert "Ryzyko i stres" in content
    assert "Dochód netto: 5000 PLN" in content
    assert "Maks. obciążenie" in content
    assert "507.51" in content


def test_pdf_analysis_column_headings_use_legible_white_text() -> None:
    document = _document(sample_snapshot())
    section = ReportSection(
        "Wrażliwość kosztu",
        ("Stopa: 0.12",),
        ("Stopa roczna (ułamek)", "Koszt (PLN)"),
        ((Decimal("0.12"), Decimal("15.02")),),
        (ReportBinding(document.cases[0].snapshot, "scenario-1"),),
    )
    document = build_report(document.cases, document.generated_at, sections=(section,))
    page = PdfReader(BytesIO(render_pdf(document))).pages[-1]
    contents = page.get_contents()
    assert contents is not None
    operations = contents.operations
    heading_index = next(
        index
        for index, (operands, operator) in enumerate(operations)
        if operator == b"Tj" and str(operands[0]).startswith("Stopa roczna")
    )
    color = next(
        operands for operands, operator in reversed(operations[:heading_index]) if operator == b"rg"
    )
    assert tuple(float(value) for value in color) == (1.0, 1.0, 1.0)


def test_pdf_references_long_user_rate_source_without_repeating_it_in_schedule() -> None:
    long_source = "Długa nazwa źródła stopy " * 12
    rate = FixedRate(Decimal("0.12"), long_source)
    original = sample_snapshot()
    snapshot = replace(
        original,
        rate_plan=rate,
        result=simulate(original.terms, rate, original.overpayments),
    )
    reader = PdfReader(BytesIO(render_pdf(_document(snapshot))))
    content = " ".join(" ".join(page.extract_text().split()) for page in reader.pages)

    assert len(reader.pages) <= 3
    assert "Źródła stóp w harmonogramie: [1] fixed" in content
    assert "Długa nazwa źródła stopy" in content
    assert content.count("[1]") >= 3


@pytest.mark.parametrize(
    "principal",
    ("999999999999999.99", "999999999999999999.99", "123456789012345678901.23"),
)
def test_pdf_schedule_keeps_complete_large_amounts_in_separate_columns(principal: str) -> None:
    terms = LoanTerms(Decimal(principal), 1, date(2026, 1, 31), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0.12"), "manual")
    plan = OverpaymentPlan()
    snapshot = ScenarioSnapshot({}, {}, terms, rate, plan, (), simulate(terms, rate, plan))
    reader = PdfReader(BytesIO(render_pdf(_document(snapshot))))
    schedule_page = next(page for page in reader.pages if "2026-02-28" in page.extract_text())
    spans = _spans(schedule_page)
    row = snapshot.result.rows[0]
    values = (
        str(row.period),
        row.payment_date.isoformat(),
        f"{row.nominal_annual * 100:f}%",
        f"{row.opening_balance:.2f}",
        f"{row.interest:.2f}",
        f"{row.mandatory_principal:.2f}",
        f"{row.mandatory_payment:.2f}",
        f"{row.requested_extra:.2f}",
        f"{row.applied_extra:.2f}",
        f"{row.charge_outflow:.2f}",
        f"{row.actual_cash_outflow:.2f}",
        f"{row.closing_balance:.2f}",
        "[1]",
    )
    widths = (34, 62, 45, 72, 58, 60, 78, 56, 56, 48, 75, 72, 47)
    left = next(x for value, x, _y, _width in spans if value == "Miesiąc") - 4
    bounds = [left]
    for width in widths:
        bounds.append(bounds[-1] + width)
    date_y = next(y for value, _x, y, _width in spans if value == row.payment_date.isoformat())
    for column, expected in enumerate(values):
        pieces = [
            span
            for span in spans
            if bounds[column] <= span[1] < bounds[column + 1] and date_y - 20 < span[2] < date_y + 7
        ]
        assert (
            "".join(piece[0] for piece in sorted(pieces, key=lambda piece: -piece[2])) == expected
        )
        assert all(x + width <= bounds[column + 1] - 2 for _text, x, _y, width in pieces)


@pytest.mark.parametrize("principal", ("999999999999999999.99", "123456789012345678901.23"))
def test_pdf_chart_large_value_labels_stay_inside_their_drawings(principal: str) -> None:
    terms = LoanTerms(Decimal(principal), 1, date(2026, 1, 31), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0.12"), "manual")
    plan = OverpaymentPlan()
    snapshot = ScenarioSnapshot({}, {}, terms, rate, plan, (), simulate(terms, rate, plan))
    page = PdfReader(BytesIO(render_pdf(_document(snapshot)))).pages[0]
    spans = _spans(page)
    balance_title_x = next(x for value, x, _y, _width in spans if value == "Saldo kredytu")
    cost_title_x = next(x for value, x, _y, _width in spans if value == "Koszt finansowania")
    balance_right = balance_title_x - 8 + 370
    cost_right = cost_title_x - 8 + 370
    maximum = f"{snapshot.result.initial_debt:.2f}"
    interest = f"{snapshot.result.total_interest:.2f}"
    balance_label = next(span for span in spans if span[0] == maximum and span[1] < cost_title_x)
    cost_label = next(span for span in spans if span[0] == interest and span[1] > cost_title_x)
    assert balance_label[1] + balance_label[3] <= balance_right - 4
    assert cost_label[1] + cost_label[3] <= cost_right - 4


def test_pdf_discloses_requested_and_applied_overpayment() -> None:
    terms = LoanTerms(Decimal("1000.00"), 2, date(2026, 1, 31), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0.12"), "manual")
    plan = OverpaymentPlan(one_time=(ExtraPayment(1, Decimal("2000.00")),))
    snapshot = ScenarioSnapshot({}, {}, terms, rate, plan, (), simulate(terms, rate, plan))

    pages = PdfReader(BytesIO(render_pdf(_document(snapshot)))).pages
    schedule_page = next(page for page in pages if "2026-02-28" in page.extract_text())
    spans = _spans(schedule_page)
    date_y = next(y for value, _x, y, _width in spans if value == "2026-02-28")
    assert any(
        value == "2000.00" and 443 <= x < 499 and abs(y - date_y) < 1
        for value, x, y, _width in spans
    )
    assert any(
        value == "502.49" and 499 <= x < 555 and abs(y - date_y) < 1
        for value, x, y, _width in spans
    )


def test_pdf_long_source_does_not_expand_full_schedule_excessively() -> None:
    terms = LoanTerms(Decimal("100000.00"), 360, date(2026, 1, 31), InstallmentType.ANNUITY)
    long_source = "Długa nazwa źródła stopy " * 8
    rate = FixedRate(Decimal("0.12"), long_source)
    plan = OverpaymentPlan()
    snapshot = ScenarioSnapshot({}, {}, terms, rate, plan, (), simulate(terms, rate, plan))

    reader = PdfReader(BytesIO(render_pdf(_document(snapshot))))
    content = " ".join(page.extract_text() for page in reader.pages)

    assert len(reader.pages) <= 14
    assert long_source.strip() in " ".join(content.split())
    assert content.count("[1]") == 361  # one legend entry and one reference per payment
    assert len(snapshot.result.rows) == 360
    assert all(content.count(row.payment_date.isoformat()) == 1 for row in snapshot.result.rows)
    last_spans = _spans(reader.pages[-1])
    last_y = next(y for value, _x, y, _width in last_spans if value == "2056-01-31")
    assert any(value == "360" and 34 <= x < 68 and y == last_y for value, x, y, _w in last_spans)
    assert any(
        value == "0.00" and 678 <= x < 750 and abs(y - last_y) < 1
        for value, x, y, _width in last_spans
    )
