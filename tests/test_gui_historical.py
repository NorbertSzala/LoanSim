"""Offscreen historical CSV workflow with a real repository and worker."""

from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import cast

import pytest
from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from loansim.core.amortization import simulate
from loansim.core.rates import VariableRate
from loansim.data.repository import ScenarioRepository
from loansim.gui.historical_view import HistoricalView
from loansim.gui.main_window import create_window
from loansim.providers.monthly import select_monthly_path


def _until(app: QCoreApplication, condition: Callable[[], bool]) -> None:
    for _ in range(500):
        app.processEvents()
        if condition():
            return
        QTest.qWait(10)
    raise AssertionError("historical worker did not finish")


def _source(tmp_path: Path) -> Path:
    path = tmp_path / "rates.csv"
    path.write_text(
        "index_name,tenor,index_definition,source_name,observed_on,published_on,"
        "annual_percent,kind\n"
        "TEST INDEX,1M,Fictional annual index,Unverified user CSV,"
        "2024-12-31,2024-12-31,12,observed\n"
        "TEST INDEX,1M,Fictional annual index,Unverified user CSV,"
        "2025-01-31,2025-01-31,24,observed\n",
        encoding="utf-8",
    )
    return path


def test_long_source_identity_and_full_hash_are_in_series_tooltip(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    long_name = "Synthetic source " + "Very long source name " * 24
    raw = _source(tmp_path).read_text(encoding="utf-8").replace("Unverified user CSV", long_name)
    series = ScenarioRepository(tmp_path / "history.sqlite3").import_rate_series(raw.encode())
    view = HistoricalView()
    view.resize(580, 500)
    view.show()
    view.set_series((series,))
    app.processEvents()
    tooltip = view.series_combo.toolTip()
    assert series.index_name in tooltip
    assert series.tenor in tooltip
    assert series.source_name in tooltip
    assert series.content_sha256 in tooltip
    assert view.series_combo.itemData(0, Qt.ItemDataRole.ToolTipRole) == tooltip
    assert view.horizontalScrollBar().maximum() == 0
    view.close()


def test_import_run_save_reopen_and_guard_linked_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    window = create_window(db_path=db)
    window.show()
    for key, value in (
        ("price", "1200.00"),
        ("down_payment", "200.00"),
        ("term_months", "2"),
        ("nominal_annual", "0.12"),
        ("margin", "0"),
    ):
        window.form.fields[key].setText(value)
    window.form.installment_type.setCurrentIndex(1)
    source = _source(tmp_path)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), "CSV"))
    QTest.mouseClick(window.historical_view.import_button, Qt.MouseButton.LeftButton)
    _until(app, lambda: window.historical_view.series_combo.count() == 1)
    assert len(ScenarioRepository(db).list_rate_series()) == 1

    window.historical_view.start_date.setText("2025-01-01")
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    QTest.mouseClick(window.historical_view.run_button, Qt.MouseButton.LeftButton)
    _until(app, lambda: window.current_snapshot is not None and not window._tasks)
    assert window.current_snapshot is not None
    assert window.current_snapshot.result.total_interest == 20
    assert window.historical_view.selected_table.rowCount() == 2
    assert window.form.fields["start_date"].text() == "2025-01-01"
    assert "historical_series_sha256" in window.current_snapshot.original_inputs

    QTest.mouseClick(window.result_view.save_button, Qt.MouseButton.LeftButton)
    _until(app, lambda: len(ScenarioRepository(db).list_scenarios()) == 1)
    digest = ScenarioRepository(db).list_rate_series()[0].content_sha256
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    QTest.mouseClick(window.historical_view.delete_button, Qt.MouseButton.LeftButton)
    _until(app, lambda: not window._tasks)
    assert ScenarioRepository(db).get_rate_series(digest) is not None
    assert "powiąz" in window.historical_view.message.text().lower()

    window.form.notes.setPlainText("draft")
    window.history.scenarios.setCurrentRow(0)
    QTest.mouseClick(window.history.open_button, Qt.MouseButton.LeftButton)
    _until(app, lambda: window.form.notes.toPlainText() == "")
    assert window.current_snapshot is not None
    assert window.current_snapshot.original_inputs["historical_series_sha256"] == digest
    snapshot = window.current_snapshot
    assert isinstance(snapshot.rate_plan, VariableRate)
    series = ScenarioRepository(db).get_rate_series(digest)
    assert series is not None
    metadata = cast(dict[str, object], snapshot.original_inputs["historical_backtest"])
    repeated_path = select_monthly_path(
        series,
        start_date=snapshot.terms.start_date,
        term_months=snapshot.terms.term_months,
        margin=snapshot.rate_plan.margin,
        as_of_date=date.fromisoformat(str(metadata["as_of_date"])),
    )
    assert repeated_path.rate_plan == snapshot.rate_plan
    assert (
        simulate(
            snapshot.terms, repeated_path.rate_plan, snapshot.overpayments, charges=snapshot.charges
        )
        == snapshot.result
    )
    window.form.notes.setPlainText("Revised description")
    assert window.current_snapshot is not None
    assert window.current_snapshot.original_inputs["historical_series_sha256"] == digest
    QTest.mouseClick(window.result_view.save_button, Qt.MouseButton.LeftButton)
    _until(
        app,
        lambda: (
            (saved := ScenarioRepository(db).get(ScenarioRepository(db).list_scenarios()[0].id))
            is not None
            and saved.notes == "Revised description"
        ),
    )
    window.history.scenarios.setCurrentRow(0)
    QTest.mouseClick(window.history.delete_button, Qt.MouseButton.LeftButton)
    _until(app, lambda: not ScenarioRepository(db).list_scenarios())
    QTest.mouseClick(window.historical_view.delete_button, Qt.MouseButton.LeftButton)
    _until(app, lambda: ScenarioRepository(db).get_rate_series(digest) is None)
    window._dirty = False
    window.close()


def test_missing_month_shows_error_and_preserves_form(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    window = create_window(db_path=tmp_path / "history.sqlite3")
    for key, value in (
        ("price", "1200.00"),
        ("down_payment", "200.00"),
        ("term_months", "2"),
        ("nominal_annual", "0.12"),
        ("margin", "0"),
    ):
        window.form.fields[key].setText(value)
    source = _source(tmp_path)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args: (str(source), "CSV"))
    window.historical_view.import_button.click()
    _until(app, lambda: window.historical_view.series_combo.count() == 1)
    original = window.form.export_state()
    window.historical_view.start_date.setText("2023-01-01")
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    window.historical_view.run_button.click()
    _until(app, lambda: "brak" in window.historical_view.message.text().lower())
    assert window.form.export_state() == original
    assert window.current_snapshot is None
    window._dirty = False
    window.close()


def test_backtest_refusal_preserves_unsaved_form_without_starting_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    window = create_window(db_path=tmp_path / "history.sqlite3")
    _until(app, lambda: not window._tasks)
    window.form.fields["price"].setText("1200.00")
    window.form.fields["down_payment"].setText("200.00")
    window.form.fields["term_months"].setText("2")
    window.form.fields["margin"].setText("0")
    original = window.form.export_state()
    questions: list[str] = []
    queued: list[object] = []

    def refuse(*args: object) -> QMessageBox.StandardButton:
        questions.append(str(args[2]))
        return QMessageBox.StandardButton.No

    monkeypatch.setattr(QMessageBox, "question", refuse)
    monkeypatch.setattr(window, "_run", lambda *args: queued.append(args))
    window._run_historical("a" * 64, "2025-01-01")

    assert len(questions) == 1
    assert queued == []
    assert window.form.export_state() == original
    window._dirty = False
    window.close()


def test_editing_imported_rate_detaches_source_and_marks_path_hypothetical(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    series = ScenarioRepository(db).import_rate_series(_source(tmp_path).read_bytes())
    window = create_window(db_path=db)
    _until(app, lambda: window.historical_view.series_combo.count() == 1)
    for key, value in (
        ("price", "1200.00"),
        ("down_payment", "200.00"),
        ("term_months", "2"),
        ("nominal_annual", "0.12"),
        ("margin", "0"),
    ):
        window.form.fields[key].setText(value)
    window.form.installment_type.setCurrentIndex(1)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    window._run_historical(series.content_sha256, "2025-01-01")
    _until(app, lambda: window.current_snapshot is not None and not window._tasks)

    second_rate = window.form.rate_path.item(1, 1)
    assert second_rate is not None
    second_rate.setText("0.30")
    assert window.historical_view.selected_table.rowCount() == 0
    assert "hipotetyczn" in window.historical_view.message.text().lower()
    _until(app, lambda: window.form.calculate_button.isEnabled() and not window._tasks)
    window.form.calculate_button.click()
    _until(app, lambda: window.current_snapshot is not None and not window._tasks)

    snapshot = window.current_snapshot
    assert snapshot is not None
    assert "historical_series_sha256" not in snapshot.original_inputs
    assert isinstance(snapshot.rate_plan, VariableRate)
    assert [point.kind for point in snapshot.rate_plan.observations] == [
        "hypothetical",
        "hypothetical",
    ]
    assert all(
        point.observed_on is None and point.published_on is None
        for point in snapshot.rate_plan.observations
    )
    assert all(
        series.content_sha256 not in point.source_name for point in snapshot.rate_plan.observations
    )
    saved = ScenarioRepository(db).save("Edited", "#3355AA", "", snapshot)
    assert saved.snapshot == snapshot
    window._dirty = False
    window.close()


def test_changing_loan_amount_keeps_reproducible_csv_binding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    series = ScenarioRepository(db).import_rate_series(_source(tmp_path).read_bytes())
    window = create_window(db_path=db)
    _until(app, lambda: window.historical_view.series_combo.count() == 1)
    for key, value in (
        ("price", "1200.00"),
        ("down_payment", "200.00"),
        ("term_months", "2"),
        ("nominal_annual", "0.12"),
        ("margin", "0"),
    ):
        window.form.fields[key].setText(value)
    window.form.installment_type.setCurrentIndex(1)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    window._run_historical(series.content_sha256, "2025-01-01")
    _until(app, lambda: window.current_snapshot is not None and not window._tasks)

    window.form.fields["price"].setText("1300.00")
    _until(app, lambda: window.form.calculate_button.isEnabled() and not window._tasks)
    window.form.calculate_button.click()
    _until(app, lambda: window.current_snapshot is not None and not window._tasks)

    snapshot = window.current_snapshot
    assert snapshot is not None
    assert snapshot.terms.purchase_loan == 1100
    assert snapshot.original_inputs["historical_series_sha256"] == series.content_sha256
    assert snapshot.result.total_interest == 22
    saved = ScenarioRepository(db).save("Adjusted loan", "#3355AA", "", snapshot)
    reopened = ScenarioRepository(db).get(saved.id)
    assert reopened is not None and reopened.snapshot == snapshot
    window._open(saved.id)
    _until(app, lambda: window.current_id == saved.id and not window._tasks)
    second_rate = window.form.rate_path.item(1, 1)
    assert second_rate is not None
    second_rate.setText("0.30")
    assert window._historical_baseline is None
    rows = cast(list[list[str]], window.form.export_state()["rate_path"])
    assert all(row[2] == "hypothetical" for row in rows)
    window._dirty = False
    window.close()


def test_late_historical_failure_does_not_replace_feedback_for_changed_form(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    window = create_window(db_path=tmp_path / "history.sqlite3")
    _until(app, lambda: not window._tasks)
    for key, value in (
        ("price", "1200.00"),
        ("down_payment", "200.00"),
        ("term_months", "2"),
        ("nominal_annual", "0.12"),
        ("margin", "0"),
    ):
        window.form.fields[key].setText(value)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    queued: list[tuple[object, object, Callable[[str], None]]] = []
    monkeypatch.setattr(
        window, "_run", lambda operation, ready, failed: queued.append((operation, ready, failed))
    )
    window._run_historical("a" * 64, "2025-01-01")
    assert len(queued) == 1

    window.form.fields["price"].setText("1300.00")
    current_message = window.historical_view.message.text()
    queued[0][2]("no rate published before model month 2025-01-01")

    assert window.historical_view.message.text() == current_message
    assert window.historical_view.run_button.isEnabled()
    window._dirty = False
    window.close()


def test_superseded_rate_list_failure_preserves_current_feedback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    window = create_window(db_path=tmp_path / "history.sqlite3")
    _until(app, lambda: not window._tasks)
    queued: list[tuple[object, object, Callable[[str], None]]] = []
    monkeypatch.setattr(
        window, "_run", lambda operation, ready, failed: queued.append((operation, ready, failed))
    )
    window._refresh_rate_series()
    window._refresh_rate_series()
    window.historical_view.message.setText("Current feedback")
    window.historical_view.selected_table.setRowCount(1)

    queued[0][2]("Old refresh failed")

    assert window.historical_view.message.text() == "Current feedback"
    assert window.historical_view.selected_table.rowCount() == 1
    window._dirty = False
    window.close()
