"""Offscreen time-value analysis, stale-worker protection, and exports."""

from collections.abc import Callable
from dataclasses import replace
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from threading import Event

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from PySide6.QtCore import QCoreApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from loansim.analysis.time_value import TimeValueResult, analyze_time_value
from loansim.core.amortization import simulate
from loansim.core.models import InstallmentType, LoanTerms, OverpaymentPlan
from loansim.core.rates import FixedRate
from loansim.data.codec import ScenarioSnapshot
from loansim.data.repository import SavedScenario, ScenarioRepository
from test_data_codec import sample_snapshot


def _until(app: QCoreApplication, condition: Callable[[], bool]) -> None:
    for _ in range(500):
        app.processEvents()
        if condition():
            return
        QTest.qWait(10)
    raise AssertionError("time-value worker did not finish")


def test_time_value_view_shows_signed_values_and_clears_after_input_edit() -> None:
    from loansim.gui.time_value_view import TimeValueView

    _app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    saved = SavedScenario("id", "Example", "#3355AA", "", "", "", "0.1.0", snapshot)
    view = TimeValueView()
    view.set_scenario(saved)
    view.inflation_input.setText("0")
    view.discount_input.setText("0.20")
    requests: list[tuple[Decimal, Decimal]] = []
    view.run_requested.connect(lambda pi, discount: requests.append((pi, discount)))
    view.run_button.click()
    assert requests == [(Decimal("0"), Decimal("0.20"))]

    view.set_result(
        analyze_time_value(snapshot, inflation_annual=Decimal("0"), discount_annual=Decimal("0.20"))
    )
    assert "-7.82 PLN" in view.present_result.text()
    assert "15.02 PLN" in view.inflation_result.text()
    assert view.periods_table.rowCount() == 3
    assert view.export_pdf_button.isEnabled()
    view.discount_input.setText("0.10")
    assert view.present_result.text() == ""
    assert view.periods_table.rowCount() == 0
    assert not view.export_pdf_button.isEnabled()
    view.close()


def test_window_analyzes_saved_history_without_replacing_unsaved_form(tmp_path: Path) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    ScenarioRepository(db).save("Example", "#3355AA", "", sample_snapshot())
    window = create_window(db_path=db)
    _until(app, lambda: window.history.scenarios.count() == 1 and not window._tasks)
    window.form.fields["price"].setText("1300.00")
    window.history.scenarios.setCurrentRow(0)
    window.history.time_value_button.click()
    _until(app, lambda: window.tabs.currentWidget() is window.time_value_view)
    assert window.form.fields["price"].text() == "1300.00"
    window.time_value_view.inflation_input.setText("0")
    window.time_value_view.discount_input.setText("0.20")
    window.time_value_view.run_button.click()
    _until(app, lambda: window.time_value_view.periods_table.rowCount() == 3)
    assert "-7.82 PLN" in window.time_value_view.present_result.text()
    assert window.form.fields["price"].text() == "1300.00"
    window._dirty = False
    window.close()


def test_late_time_value_result_is_discarded_after_rate_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import loansim.gui.main_window as main_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    saved = ScenarioRepository(db).save("Example", "#3355AA", "", sample_snapshot())
    window = main_window.create_window(db_path=db)
    window._show_time_value(saved.id)
    _until(app, lambda: window._time_value_record is not None and not window._tasks)
    started = Event()
    release = Event()

    def delayed(
        snapshot: ScenarioSnapshot, *, inflation_annual: Decimal, discount_annual: Decimal
    ) -> TimeValueResult:
        started.set()
        if not release.wait(5):
            raise TimeoutError("time-value test worker was not released")
        return analyze_time_value(
            snapshot, inflation_annual=inflation_annual, discount_annual=discount_annual
        )

    monkeypatch.setattr(main_window, "analyze_time_value", delayed)
    window.time_value_view.inflation_input.setText("0")
    window.time_value_view.discount_input.setText("0.20")
    window.time_value_view.run_button.click()
    _until(app, started.is_set)
    window.time_value_view.discount_input.setText("0.10")
    release.set()
    _until(app, lambda: not window._tasks)
    assert window.time_value_view.present_result.text() == ""
    assert not window.time_value_view.export_pdf_button.isEnabled()
    window.close()


def test_time_value_gui_exports_pdf_and_xlsx(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    saved = ScenarioRepository(db).save("Example", "#3355AA", "", sample_snapshot())
    window = create_window(db_path=db)
    window._show_time_value(saved.id)
    _until(app, lambda: window._time_value_record is not None and not window._tasks)
    window.time_value_view.inflation_input.setText("0")
    window.time_value_view.discount_input.setText("0.20")
    window.time_value_view.run_button.click()
    _until(app, lambda: window.time_value_view.export_pdf_button.isEnabled())

    pdf_target = tmp_path / "time-value.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(pdf_target), ""))
    window.time_value_view.export_pdf_button.click()
    _until(app, lambda: pdf_target.exists() and not window._tasks)
    pdf_text = " ".join(page.extract_text() for page in PdfReader(pdf_target).pages)
    assert "Wartość bieżąca i koszt po inflacji" in pdf_text
    assert "-7.82" in pdf_text

    xlsx_target = tmp_path / "time-value.xlsx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(xlsx_target), ""))
    window.time_value_view.export_xlsx_button.click()
    _until(app, lambda: xlsx_target.exists() and not window._tasks)
    workbook = load_workbook(BytesIO(xlsx_target.read_bytes()))
    assert workbook["Analiza 1"]["A1"].value == "Wartość bieżąca i koszt po inflacji"
    window.close()


def test_time_value_export_rejects_deleted_saved_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    saved = ScenarioRepository(db).save("Example", "#3355AA", "", sample_snapshot())
    window = create_window(db_path=db)
    window._show_time_value(saved.id)
    _until(app, lambda: window._time_value_record is not None and not window._tasks)
    window.time_value_view.inflation_input.setText("0")
    window.time_value_view.discount_input.setText("0.20")
    window.time_value_view.run_button.click()
    _until(app, lambda: window.time_value_view.export_pdf_button.isEnabled())

    ScenarioRepository(db).delete(saved.id)
    target = tmp_path / "stale.pdf"
    warnings: list[str] = []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(target), ""))
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: warnings.append(args[2]))
    window.time_value_view.export_pdf_button.click()
    _until(app, lambda: bool(warnings) and not window._tasks)

    assert not target.exists()
    assert warnings
    window.close()


def test_time_value_view_compacts_extreme_negative_rate_values() -> None:
    from loansim.gui.time_value_view import TimeValueView

    _app = QApplication.instance() or QApplication([])
    terms = LoanTerms(Decimal("1200.00"), 1200, date(2026, 1, 1), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0"), "manual")
    snapshot = replace(
        sample_snapshot(),
        terms=terms,
        rate_plan=rate,
        overpayments=OverpaymentPlan(),
        result=simulate(terms, rate),
    )
    view = TimeValueView()
    view.set_result(
        analyze_time_value(
            snapshot, inflation_annual=Decimal("-0.99"), discount_annual=Decimal("-0.99")
        )
    )

    assert "E+" in view.present_result.text()
    last_value = view.periods_table.item(1200, 3)
    assert last_value is not None
    assert len(last_value.text()) < 30
    assert "E+" in last_value.text()
    view.close()
