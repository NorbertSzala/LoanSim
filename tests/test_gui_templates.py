"""Offscreen template workflow against the real form, worker, and SQLite store."""

import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QCoreApplication, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

import loansim.gui.main_window as main_window
from loansim.analysis.backtest import run_historical_backtest
from loansim.core.amortization import simulate
from loansim.data.repository import ScenarioRepository
from loansim.gui.main_window import create_window
from test_gui_historical import _source
from test_gui_workflow import _prepared_snapshot


def _until(app: QCoreApplication, condition: Callable[[], bool]) -> None:
    for _ in range(500):
        app.processEvents()
        if condition():
            return
        QTest.qWait(10)
    raise AssertionError("template worker did not finish")


def test_template_application_is_an_editable_unsaved_draft(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    window = create_window(db_path=db)
    for key, value in (
        ("price", "1200.00"),
        ("down_payment", "200.00"),
        ("term_months", "2"),
        ("nominal_annual", "0.12"),
    ):
        window.form.fields[key].setText(value)
    window.form.name.setText("Source scenario")
    window.form.color.setText("#AA5533")
    window.form.notes.setPlainText("Source notes")
    _until(app, lambda: window.form.calculate_button.isEnabled() and not window._tasks)
    window.form.calculate_button.click()
    _until(app, lambda: window.current_snapshot is not None)
    window.result_view.save_button.click()
    _until(app, lambda: window.history.scenarios.count() == 1 and not window._tasks)

    monkeypatch.setattr(QInputDialog, "getText", lambda *args: ("My template", True))
    window.history.scenarios.setCurrentRow(0)
    window.history.create_template_button.click()
    _until(app, lambda: window.template_view.templates.count() == 1 and not window._tasks)
    assert len(ScenarioRepository(db).list_scenarios()) == 1

    window.form.fields["price"].setText("1400.00")
    original = window.form.export_state()
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.No)
    window.template_view.templates.setCurrentRow(0)
    window.template_view.apply_button.click()
    QTest.qWait(50)
    assert window.form.export_state() == original

    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    _until(app, lambda: window.form.calculate_button.isEnabled() and not window._tasks)
    original_simulate = simulate
    simulation_calls = 0

    def count_simulations(*args: Any, **kwargs: Any) -> Any:
        nonlocal simulation_calls
        simulation_calls += 1
        return original_simulate(*args, **kwargs)

    monkeypatch.setattr(main_window, "simulate", count_simulations)
    window.template_view.apply_button.click()
    _until(app, lambda: window.form.fields["price"].text() == "1200.00" and not window._tasks)
    _until(app, lambda: window.form.calculate_button.isEnabled() and not window._tasks)
    assert simulation_calls == 0
    assert window._preview_snapshot is None
    assert window.form.name.text() == "Source scenario"
    assert window.form.color.text() == "#AA5533"
    assert window.form.notes.toPlainText() == "Source notes"
    assert window.current_id is None
    assert window.current_snapshot is None
    assert not window.result_view.save_button.isEnabled()
    assert window.result_view.total_interest.text() == "—"
    assert window.result_view.schedule.rowCount() == 0
    assert window.result_view.chart.canvas.values == ()
    assert window.tabs.currentIndex() == 0
    assert window._dirty
    window.form.notes.setPlainText("Edited draft")
    _until(app, lambda: window.form.calculate_button.isEnabled() and not window._tasks)
    assert simulation_calls == 0
    window.form.calculate_button.click()
    _until(app, lambda: window.current_snapshot is not None)
    assert simulation_calls == 1
    window.result_view.save_button.click()
    _until(app, lambda: len(ScenarioRepository(db).list_scenarios()) == 2)
    assert ScenarioRepository(db).list_templates()[0].name == "My template"
    window._dirty = False
    window.close()
    reopened = create_window(db_path=db)
    _until(app, lambda: reopened.template_view.templates.count() == 1 and not reopened._tasks)
    assert reopened.template_view.templates.item(0).text() == "My template"
    reopened.close()


def test_historical_template_recalculates_with_the_original_csv_link(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    series = repo.import_rate_series(_source(tmp_path).read_bytes())
    window = create_window(db_path=db)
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
    window.result_view.save_button.click()
    _until(app, lambda: window.history.scenarios.count() == 1 and not window._tasks)

    monkeypatch.setattr(QInputDialog, "getText", lambda *args: ("CSV template", True))
    window.history.scenarios.setCurrentRow(0)
    window.history.create_template_button.click()
    _until(app, lambda: window.template_view.templates.count() == 1 and not window._tasks)
    source_id = repo.list_scenarios()[0].id
    repo.delete(source_id)
    with pytest.raises(ValueError, match="linked"):
        repo.delete_rate_series(series.content_sha256)
    window._delete_historical(series.content_sha256)
    _until(app, lambda: not window._tasks)
    assert "szablon" in window.historical_view.message.text().lower()

    original_backtest = run_historical_backtest
    backtest_calls = 0

    def count_backtests(*args: Any, **kwargs: Any) -> Any:
        nonlocal backtest_calls
        backtest_calls += 1
        return original_backtest(*args, **kwargs)

    monkeypatch.setattr(main_window, "run_historical_backtest", count_backtests)
    window.template_view.templates.setCurrentRow(0)
    window.template_view.apply_button.click()
    _until(
        app, lambda: window.form.fields["start_date"].text() == "2025-01-01" and not window._tasks
    )
    assert window.current_snapshot is None
    _until(app, lambda: window.form.calculate_button.isEnabled() and not window._tasks)
    assert backtest_calls == 0
    assert window._preview_snapshot is None
    QTest.mouseClick(window.form.calculate_button, Qt.MouseButton.LeftButton)
    _until(app, lambda: window.current_snapshot is not None and not window._tasks)
    assert backtest_calls == 1
    assert window.current_snapshot is not None
    assert window.current_snapshot.original_inputs["historical_series_sha256"] == (
        series.content_sha256
    )
    window._dirty = False
    window.close()


def test_template_rename_delete_and_name_limit_are_visible_in_gui(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    window = create_window(db_path=db)
    snapshot = _prepared_snapshot(app, window)
    source = ScenarioRepository(db).save("Original", "#3355AA", "", snapshot)
    window._refresh_history()
    _until(app, lambda: window.history.scenarios.count() == 1 and not window._tasks)
    window.history.scenarios.setCurrentRow(0)
    monkeypatch.setattr(QInputDialog, "getText", lambda *args: ("A" * 81, True))
    window.history.create_template_button.click()
    _until(app, lambda: not window._tasks)
    assert ScenarioRepository(db).list_templates() == ()
    assert "nazw" in window.statusBar().currentMessage().lower()

    monkeypatch.setattr(QInputDialog, "getText", lambda *args: ("First", True))
    window.history.create_template_button.click()
    _until(app, lambda: window.template_view.templates.count() == 1 and not window._tasks)
    monkeypatch.setattr(QInputDialog, "getText", lambda *args: ("Renamed", True))
    window.template_view.templates.setCurrentRow(0)
    window.template_view.rename_button.click()
    _until(app, lambda: window.template_view.templates.item(0).text() == "Renamed")
    assert ScenarioRepository(db).get(source.id) is not None

    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.No)
    window.template_view.delete_button.click()
    assert len(ScenarioRepository(db).list_templates()) == 1
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    window.template_view.delete_button.click()
    _until(app, lambda: window.template_view.templates.count() == 0 and not window._tasks)
    assert ScenarioRepository(db).list_templates() == ()
    window._dirty = False
    window.close()


def test_late_template_open_does_not_replace_newer_draft(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    window = create_window(db_path=db)
    snapshot = _prepared_snapshot(app, window)
    repo = ScenarioRepository(db)
    source = repo.save("Original", "#3355AA", "", snapshot)
    second_source = repo.save("Other source", "#3355AA", "", snapshot)
    first = repo.create_template(source.id, "First")
    second = repo.create_template(second_source.id, "Second")
    _until(app, lambda: not window._tasks)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    queued: list[tuple[Callable[[], object], Callable[[Any], None]]] = []

    def defer(
        operation: Callable[[], object], on_success: Callable[[Any], None], *_args: object
    ) -> None:
        queued.append((operation, on_success))

    monkeypatch.setattr(window, "_run", defer)
    window._apply_template(first.id)
    window._apply_template(second.id)
    assert len(queued) == 2
    queued[1][1](queued[1][0]())
    assert window.form.name.text() == "Other source"
    queued[0][1](queued[0][0]())
    assert window.form.name.text() == "Other source"
    assert window.current_snapshot is None
    window._dirty = False
    window.close()


@pytest.mark.parametrize(
    ("action", "method", "error"),
    [
        ("create", "create_template", "source scenario changed while creating template"),
        ("open", "get_template", "template input integrity check failed"),
        ("rename", "rename_template", "template input integrity check failed"),
        ("delete", "delete_template", "database is locked"),
    ],
)
def test_template_worker_errors_are_localized(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    action: str,
    method: str,
    error: str,
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    window = create_window(db_path=db)
    snapshot = _prepared_snapshot(app, window)
    repo = ScenarioRepository(db)
    source = repo.save("Source", "#3355AA", "", snapshot)
    template = repo.create_template(source.id, "List label")
    _until(app, lambda: not window._tasks)
    monkeypatch.setattr(QInputDialog, "getText", lambda *args: ("List label", True))
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)

    def fail(*_args: Any, **_kwargs: Any) -> Any:
        raise ValueError(error)

    monkeypatch.setattr(ScenarioRepository, method, fail)
    window.statusBar().clearMessage()
    if action == "create":
        window._create_template(source.id)
    elif action == "open":
        window._apply_template(template.id)
    elif action == "rename":
        window._rename_template(template.id)
    else:
        window._delete_template(template.id)
    _until(app, lambda: not window._tasks and bool(window.statusBar().currentMessage()))
    message = window.statusBar().currentMessage()
    assert "Nie można" in message
    assert error not in message
    assert error not in window.form.error_label.text()
    window._dirty = False
    window.close()


def test_corrupt_template_open_keeps_current_form_and_shows_polish_integrity_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    window = create_window(db_path=db)
    snapshot = _prepared_snapshot(app, window)
    repo = ScenarioRepository(db)
    source = repo.save("Source", "#3355AA", "", snapshot)
    template = repo.create_template(source.id, "List label")
    with sqlite3.connect(db) as connection:
        connection.execute(
            "UPDATE scenario_templates SET inputs_json=? WHERE id=?", ("{}", template.id)
        )
    _until(app, lambda: not window._tasks)
    before = window.form.export_state()
    before_result = window.current_snapshot
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)

    window._apply_template(template.id)
    _until(app, lambda: not window._tasks and "Nie można" in window.statusBar().currentMessage())

    assert "integralności" in window.statusBar().currentMessage()
    assert window.form.export_state() == before
    assert window.current_snapshot is before_result
    window._dirty = False
    window.close()


def test_stale_worker_failures_do_not_replace_newer_scenario_or_template(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    window = create_window(db_path=db)
    snapshot = _prepared_snapshot(app, window)
    repo = ScenarioRepository(db)
    source = repo.save("Current source", "#3355AA", "", snapshot)
    template = repo.create_template(source.id, "List label")
    _until(app, lambda: not window._tasks)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    queued: list[
        tuple[Callable[[], object], Callable[[Any], None], Callable[[str], None] | None]
    ] = []

    def defer(
        operation: Callable[[], object],
        on_success: Callable[[Any], None],
        on_failure: Callable[[str], None] | None = None,
    ) -> None:
        queued.append((operation, on_success, on_failure))

    monkeypatch.setattr(window, "_run", defer)
    window._apply_template(template.id)
    window._open(source.id)
    queued[1][1](queued[1][0]())
    assert window.current_id == source.id
    assert window.current_snapshot is not None
    message = window.statusBar().currentMessage()
    assert queued[0][2] is not None
    queued[0][2]("template input integrity check failed")
    assert window.statusBar().currentMessage() == message
    assert window.current_id == source.id

    queued.clear()
    window._open(source.id)
    window._apply_template(template.id)
    queued[1][1](queued[1][0]())
    assert window.current_id is None
    assert window.current_snapshot is None
    message = window.statusBar().currentMessage()
    assert queued[0][2] is not None
    queued[0][2]("scenario snapshot integrity check failed")
    assert window.statusBar().currentMessage() == message
    assert window.current_id is None
    window._dirty = False
    window.close()
