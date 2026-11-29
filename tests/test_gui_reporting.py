"""Offscreen PDF/XLSX export from current and compared results."""

from collections.abc import Callable
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Literal

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from PySide6.QtCore import QCoreApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from loansim.analysis.comparison import project_scenario
from loansim.analysis.optimization import SearchConstraints, SearchSpace
from loansim.analysis.risk import HouseholdInputs
from loansim.analysis.stress import RateControl, StressAdjustments
from loansim.core.models import InstallmentType
from loansim.data.repository import ScenarioRepository
from loansim.gui.break_even_view import BreakEvenRequest
from loansim.gui.main_window import LoanSimWindow, create_window
from loansim.gui.risk_stress_view import RiskGridRequest
from test_analysis_break_even import _pair
from test_data_codec import sample_snapshot


def _until(app: QCoreApplication, condition: Callable[[], bool]) -> None:
    for _ in range(500):
        app.processEvents()
        if condition():
            return
        QTest.qWait(10)
    raise AssertionError("export worker did not finish")


def _current_window(tmp_path: Path) -> tuple[QApplication, LoanSimWindow]:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    window = create_window(db_path=tmp_path / "history.sqlite3")
    for key, value in (
        ("price", "1200.00"),
        ("down_payment", "200.00"),
        ("term_months", "2"),
        ("nominal_annual", "0.12"),
        ("start_date", "2026-01-31"),
    ):
        window.form.fields[key].setText(value)
    _until(app, lambda: window.form.calculate_button.isEnabled() and not window._tasks)
    window._calculate()
    _until(app, lambda: window.current_snapshot is not None)
    return app, window


def test_current_unsaved_pdf_export_marks_provenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, window = _current_window(tmp_path)
    target = tmp_path / "current.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(target), ""))

    assert window.result_view.export_pdf_button.isEnabled()
    window.result_view.export_pdf_button.click()
    _until(app, lambda: target.exists() and not window._tasks)
    text = " ".join(page.extract_text() for page in PdfReader(target).pages)
    assert "niezapisany wynik" in text
    assert "15.02" in text
    window._dirty = False
    window.close()


def test_comparison_xlsx_export_contains_both_saved_schedules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repository = ScenarioRepository(db)
    first = repository.save("Pierwszy", "#3355AA", "", sample_snapshot())
    second = repository.save("Drugi", "#AA5533", "", sample_snapshot())
    window = create_window(db_path=db)
    window.comparison_view.set_comparison(
        (first, second), (project_scenario(first), project_scenario(second))
    )
    target = tmp_path / "comparison.xlsx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(target), ""))

    assert window.comparison_view.export_xlsx_button.isEnabled()
    window.comparison_view.export_xlsx_button.click()
    _until(app, lambda: target.exists() and not window._tasks)
    workbook = load_workbook(BytesIO(target.read_bytes()), read_only=False)
    assert workbook.sheetnames == [
        "Podsumowanie",
        "Założenia",
        "Harmonogram 1",
        "Harmonogram 2",
    ]
    assert workbook["Podsumowanie"]["A7"].value == "Pierwszy"
    assert workbook["Podsumowanie"]["A8"].value == "Drugi"
    window.close()


def test_existing_export_needs_yes_before_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, window = _current_window(tmp_path)
    target = tmp_path / "current.pdf"
    target.write_bytes(b"old")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(target), ""))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.No)

    window.result_view.export_pdf_button.click()
    assert target.read_bytes() == b"old"
    assert not window._tasks

    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    window.result_view.export_pdf_button.click()
    _until(app, lambda: target.read_bytes() != b"old" and not window._tasks)
    assert target.read_bytes().startswith(b"%PDF-")
    window._dirty = False
    window.close()


def test_current_stress_is_exported_only_while_its_inputs_are_current(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, window = _current_window(tmp_path)
    window._show_risk()
    window._run_risk(HouseholdInputs(monthly_income=Decimal("5000")), StressAdjustments())
    _until(app, lambda: not window._tasks)
    first = tmp_path / "with-risk.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(first), ""))
    window._export_current("pdf")
    _until(app, lambda: first.exists() and not window._tasks)
    content = " ".join(page.extract_text() for page in PdfReader(first).pages)
    assert "Ryzyko i stres" in content

    window.risk_stress_view.income_input.setText("6000.00")
    second = tmp_path / "without-risk.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(second), ""))
    window._export_current("pdf")
    _until(app, lambda: second.exists() and not window._tasks)
    content = " ".join(page.extract_text() for page in PdfReader(second).pages)
    assert "Ryzyko i stres" not in content
    window._dirty = False
    window.close()


def test_current_optimization_is_included_in_xlsx(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, window = _current_window(tmp_path)
    snapshot = window.current_snapshot
    assert snapshot is not None
    window._show_optimization()
    _until(app, lambda: not window._tasks)
    window._run_optimization(
        SearchSpace(
            (Decimal("200.00"),),
            (2,),
            (InstallmentType.ANNUITY,),
            (snapshot.rate_plan,),
            (Decimal("0.00"),),
        ),
        SearchConstraints(),
    )
    _until(app, lambda: not window._tasks)
    target = tmp_path / "optimization.xlsx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(target), ""))

    window._export_current("xlsx")
    _until(app, lambda: target.exists() and not window._tasks)
    workbook = load_workbook(target)
    assert workbook["Analiza 1"]["A1"].value == "Optymalizacja wariantów"
    assert workbook["Analiza 1"]["A8"].value is not None
    window._dirty = False
    window.close()


def test_current_saved_risk_comparison_is_included_in_xlsx(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repository = ScenarioRepository(db)
    first = repository.save("Pierwszy", "#3355AA", "", sample_snapshot())
    second = repository.save("Drugi", "#AA5533", "", sample_snapshot())
    window = create_window(db_path=db)
    window.comparison_view.set_comparison(
        (first, second), (project_scenario(first), project_scenario(second))
    )
    window._run_risk_comparison((first, second), HouseholdInputs(monthly_income=Decimal("5000.00")))
    _until(app, lambda: not window._tasks)
    target = tmp_path / "risk-comparison.xlsx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(target), ""))

    window._export_comparison("xlsx")
    _until(app, lambda: target.exists() and not window._tasks)
    workbook = load_workbook(target)
    assert workbook["Analiza 1"]["A1"].value == "Porównanie ryzyka"
    assert workbook["Analiza 1"]["A7"].value == "Pierwszy"
    assert workbook["Analiza 1"]["A8"].value == "Drugi"
    assert workbook["Analiza 1"]["B6"].value == "Maks. obciążenie (PLN)"
    assert workbook["Analiza 1"]["D6"].value == "Maks. przekroczenie (PLN)"
    window.comparison_view.risk_income_input.setText("6000.00")
    stale_target = tmp_path / "risk-comparison-input-changed.xlsx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(stale_target), ""))
    window._export_comparison("xlsx")
    _until(app, lambda: stale_target.exists() and not window._tasks)
    assert "Analiza 1" not in load_workbook(stale_target).sheetnames
    window.close()


def test_risk_grid_export_is_removed_after_its_inputs_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, window = _current_window(tmp_path)
    _fixed, variable = _pair()
    window.current_snapshot = variable.snapshot
    window.result_view.set_result(variable.snapshot.result)
    window._show_risk()
    window._run_risk_sensitivity(
        RiskGridRequest(
            HouseholdInputs(monthly_income=Decimal("1000.00")),
            StressAdjustments(),
            (RateControl(1, Decimal("0.03")), RateControl(2, Decimal("0.06"))),
            0,
            1,
            (Decimal("0.03"),),
            (Decimal("0.06"),),
        )
    )
    _until(app, lambda: not window._tasks)
    target = tmp_path / "risk-grid.xlsx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(target), ""))
    errors: list[str] = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: errors.append(str(args[-1])))
    window._export_current("xlsx")
    _until(app, lambda: not window._tasks)
    assert target.exists(), errors
    assert load_workbook(target)["Analiza 1"]["A1"].value == "Wrażliwość ryzyka"

    window.risk_stress_view.income_input.setText("1200.00")
    stale_target = tmp_path / "risk-grid-stale.xlsx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(stale_target), ""))
    window._export_current("xlsx")
    _until(app, lambda: stale_target.exists() and not window._tasks)
    assert "Analiza 1" not in load_workbook(stale_target).sheetnames
    window._dirty = False
    window.close()


def test_break_even_export_is_removed_after_its_inputs_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repository = ScenarioRepository(db)
    fixed_source, variable_source = _pair()
    fixed = repository.save("Fixed", "#3355AA", "", fixed_source.snapshot)
    variable = repository.save("Variable", "#AA5533", "", variable_source.snapshot)
    window = create_window(db_path=db)
    window.comparison_view.set_comparison(
        (fixed, variable), (project_scenario(fixed), project_scenario(variable))
    )
    window._show_break_even(fixed, variable)
    window._run_break_even(
        BreakEvenRequest(
            (RateControl(1, Decimal("0.03")), RateControl(2, Decimal("0.06"))),
            0,
            1,
            (Decimal("0.03"), Decimal("0.06")),
            (Decimal("0.06"), Decimal("0.12")),
            None,
        )
    )
    _until(app, lambda: not window._tasks)
    window.break_even_view.slice_selector.setCurrentIndex(1)
    assert "[0.06, 0.06]" in window.break_even_view.crossings_label.text()
    target = tmp_path / "break-even.xlsx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(target), ""))
    window._export_comparison("xlsx")
    _until(app, lambda: target.exists() and not window._tasks)
    sheet = load_workbook(target)["Analiza 1"]
    assert sheet["A1"].value == "Próg opłacalności"
    assert "Wybrany przekrój: 0.06; Przedziały przecięć w próbkach: [0.06, 0.06]" in str(
        sheet["A5"].value
    )

    pdf_target = tmp_path / "break-even.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(pdf_target), ""))
    window._export_comparison("pdf")
    _until(app, lambda: pdf_target.exists() and not window._tasks)
    pdf_text = " ".join(
        " ".join(page.extract_text().split()) for page in PdfReader(pdf_target).pages
    )
    assert "Wybrany przekrój: 0.06; Przedziały przecięć w próbkach: [0.06, 0.06]" in pdf_text

    window.break_even_view.tolerance_input.setText("1.00")
    stale_target = tmp_path / "break-even-stale.xlsx"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(stale_target), ""))
    window._export_comparison("xlsx")
    _until(app, lambda: stale_target.exists() and not window._tasks)
    assert "Analiza 1" not in load_workbook(stale_target).sheetnames
    window.close()


def test_cost_sensitivity_exports_both_formats_then_real_input_change_removes_section(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, window = _current_window(tmp_path)
    window._save()
    _until(app, lambda: window.current_id is not None and not window._tasks)
    saved_id = window.current_id
    assert saved_id is not None
    window._show_sensitivity(saved_id)
    _until(app, lambda: window._sensitivity_record is not None and not window._tasks)
    window.sensitivity_view.rates_input.setText("0.00; 0.12")
    window.sensitivity_view.extras_input.setText("0.00")
    window.sensitivity_view.run_button.click()
    _until(app, lambda: window._sensitivity_section is not None and not window._tasks)

    def exported(output_format: Literal["pdf", "xlsx"], name: str) -> Path:
        target = tmp_path / f"{name}.{output_format}"
        monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args: (str(target), ""))
        window._export_current(output_format)
        _until(app, lambda: target.exists() and not window._tasks)
        return target

    first_pdf = exported("pdf", "cost-current")
    first_xlsx = exported("xlsx", "cost-current")
    assert "Wrażliwość kosztu" in PdfReader(first_pdf).pages[-1].extract_text()
    assert load_workbook(first_xlsx)["Analiza 1"]["A1"].value == "Wrażliwość kosztu"

    window.sensitivity_view.rates_input.setText("0.01; 0.12")
    stale_pdf = exported("pdf", "cost-stale")
    stale_xlsx = exported("xlsx", "cost-stale")
    assert "Wrażliwość kosztu" not in " ".join(
        page.extract_text() for page in PdfReader(stale_pdf).pages
    )
    assert "Analiza 1" not in load_workbook(stale_xlsx).sheetnames
    window.close()
