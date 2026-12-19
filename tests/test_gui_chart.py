"""Balance chart keeps a numeric alternative for every plotted point."""

from datetime import date
from decimal import Decimal
from typing import cast

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QTableWidget

from loansim.core.amortization import simulate
from loansim.core.models import ExtraPayment, InstallmentType, LoanTerms, OverpaymentPlan
from loansim.core.rates import FixedRate, RateObservation, VariableRate
from loansim.gui.chart import BalanceChart
from loansim.gui.results_view import ResultsView
from test_data_codec import sample_snapshot


def test_chart_exposes_engine_balances_in_table() -> None:
    app = QApplication.instance() or QApplication([])
    chart = BalanceChart()
    chart.set_result(sample_snapshot().result)
    app.processEvents()
    table = chart.findChild(QTableWidget, "balance_values")
    assert table is not None
    assert table.rowCount() == 3
    values = [table.item(row, 1) for row in range(3)]
    assert all(item is not None for item in values)
    assert [item.text() for item in values if item is not None] == ["1000.00", "502.49", "0.00"]


def test_chart_uses_scenario_color() -> None:
    app = QApplication.instance() or QApplication([])
    chart = BalanceChart()
    chart.set_color("#12AB34")
    app.processEvents()
    assert chart.canvas.color.name() == "#12ab34"


def test_balance_table_header_stays_readable_with_enlarged_text() -> None:
    app = cast(QApplication, QApplication.instance() or QApplication([]))
    original_font = app.font()
    large_font = QFont(original_font)
    large_font.setPointSizeF(large_font.pointSizeF() * 2.0)
    app.setFont(large_font)
    chart = None
    try:
        chart = BalanceChart()
        chart.set_result(sample_snapshot().result)
        chart.resize(720, 300)
        chart.pages.setCurrentIndex(1)
        chart.show()
        app.processEvents()
        header = chart.table.horizontalHeader()
        balance_label = chart.table.horizontalHeaderItem(1)
        assert balance_label is not None
        assert (
            header.sectionSize(1)
            >= header.fontMetrics().horizontalAdvance(balance_label.text()) + 12
        )
    finally:
        if chart is not None:
            chart.close()
        app.setFont(original_font)


def test_results_show_polish_estimate_notice() -> None:
    app = QApplication.instance() or QApplication([])
    view = ResultsView()
    view.set_result(sample_snapshot().result)
    app.processEvents()
    assert "szacun" in view.notice.text().lower()
    assert "bank" in view.notice.text().lower()


def test_results_overview_prioritizes_first_month_and_keeps_tables_secondary() -> None:
    app = QApplication.instance() or QApplication([])
    result = sample_snapshot().result
    view = ResultsView()
    view.set_result(result, scenario_name="Mieszkanie na Żoliborzu — wariant z nadpłatami")
    view.resize(600, 550)
    view.show()
    app.processEvents()

    assert view.scenario_name.text().startswith("Mieszkanie na Żoliborzu")
    assert view.scenario_name.wordWrap()
    assert "1. miesiącu" in view.first_payment_heading.text()
    assert view.first_payment.text() == f"{result.rows[0].mandatory_payment:.2f} PLN"
    assert view.financing_cost_heading.text() == "Modelowany koszt finansowania"
    assert view.financing_cost.text() == f"{result.financing_cost:.2f} PLN"
    assert "późniejsze" in view.payment_context.text().lower()
    assert not view.details_panel.isVisible()
    assert view.chart.pages.currentIndex() == 0
    assert not view.chart.table.isVisible()

    view.chart.pages.setCurrentIndex(1)
    view.details_button.click()
    app.processEvents()
    assert view.chart.table.isVisible()
    assert view.schedule.isVisible()
    view.close()


def test_stale_result_is_labeled_and_template_draft_clears_all_values() -> None:
    QApplication.instance() or QApplication([])
    view = ResultsView()
    view.set_result(sample_snapshot().result)
    view.invalidate()
    assert "nieaktualny" in view.result_state.text().lower()
    assert not view.export_pdf_button.isEnabled()
    view.clear_result()
    assert view.first_payment.text() == "—"
    assert view.chart.table.rowCount() == 0
    assert "Oblicz" in view.notice.text()


def test_reopened_result_discloses_saved_engine_version() -> None:
    app = QApplication.instance() or QApplication([])
    view = ResultsView()
    view.set_result(sample_snapshot().result, engine_version="0.0.1")
    app.processEvents()
    assert "0.0.1" in view.engine_info.text()
    assert "bez ponownego przeliczenia" in view.engine_info.text()


def test_results_disclose_constant_future_rate_assumption_and_not_rrso() -> None:
    app = QApplication.instance() or QApplication([])
    terms = LoanTerms(Decimal("1000.00"), 2, date(2026, 1, 1), InstallmentType.ANNUITY)
    rates = VariableRate(
        "Manual",
        Decimal("0.02"),
        (RateObservation(1, Decimal("0.05"), "hypothetical", "user input"),),
        date(2025, 12, 31),
    )
    result = simulate(terms, rates)
    view = ResultsView()
    view.set_result(result)
    app.processEvents()
    headers = _headers(view.schedule)
    future_source = view.schedule.item(1, headers.index("Źródło stopy"))
    assert future_source is not None
    assert future_source.text() == "Stała przyszła (założenie)"
    assert "nie RRSO" in view.rate_heading.text()


def test_results_show_principal_requested_and_applied_extra_and_nominal_cost() -> None:
    app = QApplication.instance() or QApplication([])
    terms = LoanTerms(Decimal("1000.00"), 2, date(2026, 1, 1), InstallmentType.ANNUITY)
    plan = OverpaymentPlan(one_time=(ExtraPayment(1, Decimal("1000.00")),))
    result = simulate(terms, FixedRate(Decimal("0.12")), plan)
    view = ResultsView()
    view.set_result(result)
    app.processEvents()
    headers = _headers(view.schedule)
    first = result.rows[0]
    for heading, expected in (
        ("Kapitał raty", first.mandatory_principal),
        ("Nadpłata żądana", first.requested_extra),
        ("Nadpłata zastosowana", first.applied_extra),
    ):
        item = view.schedule.item(0, headers.index(heading))
        assert item is not None
        assert item.text() == str(expected)
    assert first.requested_extra > first.applied_extra
    assert view.nominal_cost.text() == f"{result.total_nominal_loan_cost:.2f} PLN"


def test_large_pln_and_long_rate_source_remain_available_in_results() -> None:
    app = QApplication.instance() or QApplication([])
    source_name = "Źródło historyczne użytkownika " * 12
    terms = LoanTerms(Decimal("999999999999.00"), 2, date(2026, 1, 1), InstallmentType.ANNUITY)
    rates = VariableRate(
        "Manual",
        Decimal("0.02"),
        (RateObservation(1, Decimal("0.05"), "hypothetical", source_name),),
        date(2025, 12, 31),
    )
    result = simulate(terms, rates)
    view = ResultsView()
    view.set_result(result, scenario_name="Żółta Łódź — " * 12)
    view.resize(600, 550)
    view.show()
    app.processEvents()
    assert view.width() <= 600
    assert view.scenario_name.wordWrap()
    assert view.financing_cost.text() == f"{result.financing_cost:.2f} PLN"
    headers = _headers(view.schedule)
    item = view.schedule.item(0, headers.index("Pochodzenie stopy"))
    assert item is not None
    assert item.text() == source_name
    assert item.toolTip() == source_name
    view.close()


def _headers(table: QTableWidget) -> list[str]:
    items = [table.horizontalHeaderItem(index) for index in range(table.columnCount())]
    assert all(item is not None for item in items)
    return [item.text() for item in items if item is not None]
