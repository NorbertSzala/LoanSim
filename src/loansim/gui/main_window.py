"""Offline single-scenario workflow connecting Qt, core, and history."""

import os
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

from PySide6.QtCore import QCoreApplication, QStandardPaths, QThreadPool, QTimer
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import QMainWindow, QMessageBox, QScrollArea, QTabWidget

from loansim.analysis.comparison import ScenarioProjection, project_scenario
from loansim.analysis.sensitivity import SensitivityGrid, evaluate_sensitivity
from loansim.core.amortization import simulate
from loansim.data.codec import ScenarioSnapshot
from loansim.data.repository import (
    ComparisonSet,
    SavedScenario,
    SaveKind,
    ScenarioRepository,
    ScenarioSummary,
)
from loansim.gui.comparison_chart import Axis, Metric
from loansim.gui.comparison_view import ComparisonView
from loansim.gui.history_view import HistoryView
from loansim.gui.results_view import ResultsView
from loansim.gui.scenario_form import ScenarioForm
from loansim.gui.sensitivity_view import SensitivityView
from loansim.gui.strings import localize_core_error, tr
from loansim.gui.worker import Task


def _default_db_path() -> Path:
    QCoreApplication.setApplicationName(tr("app_name"))
    configured = os.environ.get("LOANSIM_DATA_DIR")
    directory = (
        Path(configured)
        if configured
        else Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
    )
    return directory / "history.sqlite3"


class LoanSimWindow(QMainWindow):
    def __init__(self, db_path: Path | None = None) -> None:
        super().__init__()
        self.setWindowTitle(tr("app_name"))
        self.resize(1100, 800)
        self.db_path = db_path or _default_db_path()
        self.pool = QThreadPool.globalInstance()
        self._tasks: list[Task] = []
        self._generation = 0
        self._open_sequence = 0
        self._history_sequence = 0
        self._comparison_sequence = 0
        self._set_open_sequence = 0
        self._active_comparison_ids: tuple[str, ...] = ()
        self._loaded_comparison_ids: tuple[str, ...] = ()
        self._sensitivity_sequence = 0
        self._sensitivity_input_revision = 0
        self._sensitivity_record: SavedScenario | None = None
        self._loading = False
        self._dirty = False
        self._saving = False
        self._close_when_idle = False
        self._preview_snapshot: ScenarioSnapshot | None = None
        self.current_id: str | None = None
        self.current_snapshot: ScenarioSnapshot | None = None
        self._snapshot_engine_version: str | None = None
        self._validation_timer = QTimer(self)
        self._validation_timer.setSingleShot(True)
        self._validation_timer.setInterval(75)
        self._validation_timer.timeout.connect(self._validate_current)

        self.tabs = QTabWidget()
        self.form = ScenarioForm()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.form)
        self.tabs.addTab(scroll, tr("tab_simulation"))
        self.result_view = ResultsView()
        self.tabs.addTab(self.result_view, tr("tab_results"))
        self.history = HistoryView()
        self.tabs.addTab(self.history, tr("tab_history"))
        self.comparison_view = ComparisonView()
        self.tabs.addTab(self.comparison_view, tr("tab_comparison"))
        self.sensitivity_view = SensitivityView()
        self.tabs.addTab(self.sensitivity_view, tr("tab_sensitivity"))
        self.setCentralWidget(self.tabs)
        self.form.changed.connect(self._form_changed)
        self.form.calculate_button.clicked.connect(self._calculate)
        self.result_view.save_button.clicked.connect(self._save)
        self.history.open_requested.connect(self._open)
        self.history.duplicate_requested.connect(self._duplicate)
        self.history.delete_requested.connect(self._delete)
        self.history.compare_requested.connect(self._compare)
        self.history.group_requested.connect(self._set_group)
        self.history.labels_requested.connect(self._set_labels)
        self.history.open_set_requested.connect(self._open_comparison_set)
        self.history.delete_set_requested.connect(self._delete_comparison_set)
        self.comparison_view.save_set_requested.connect(self._save_comparison_set)
        self.history.sensitivity_requested.connect(self._show_sensitivity)
        self.sensitivity_view.run_requested.connect(self._run_sensitivity)
        self.sensitivity_view.inputs_changed.connect(self._sensitivity_inputs_changed)
        self._refresh_history()

    def _repository(self) -> ScenarioRepository:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        return ScenarioRepository(self.db_path)

    def _run(
        self,
        operation: Callable[[], object],
        on_success: Callable[[Any], None],
        on_failure: Callable[[str], None] | None = None,
    ) -> None:
        task = Task(operation)
        self._tasks.append(task)

        def done(value: object) -> None:
            self._tasks.remove(task)
            on_success(value)
            self._close_if_idle()

        def failed(message: str) -> None:
            self._tasks.remove(task)
            if on_failure is None:
                self.statusBar().showMessage(message)
                self.form.error_label.setText(message)
            else:
                on_failure(message)
            self._close_if_idle()

        task.signals.finished.connect(done)
        task.signals.failed.connect(failed)
        self.pool.start(task)

    def _close_if_idle(self) -> None:
        if self._close_when_idle and not self._tasks:
            self._close_when_idle = False
            QTimer.singleShot(0, self.close)

    def _form_changed(self) -> None:
        if self._loading:
            return
        self._generation += 1
        self._dirty = True
        self._validation_timer.stop()
        original = self.form.export_state()
        snapshot = self.current_snapshot or self._preview_snapshot
        if snapshot is not None and self._same_financial_state(original, snapshot.original_inputs):
            updated = replace(
                snapshot,
                original_inputs=original,
            )
            valid = not self.form.error_text
            if valid and self.current_snapshot is not None:
                self._loading = True
                try:
                    self.form.restore_derived_state(snapshot.derived_inputs)
                finally:
                    self._loading = False
            if self.current_snapshot is not None:
                self.current_snapshot = updated
            else:
                self._preview_snapshot = updated
            self.result_view.save_button.setEnabled(
                valid and self.current_snapshot is not None and not self._saving
            )
            self.form.calculate_button.setEnabled(valid)
            if valid:
                self.result_view.chart.set_color(self.form.color.text())
            return
        self._preview_snapshot = None
        self.current_snapshot = None
        self._snapshot_engine_version = None
        self.result_view.invalidate()
        self.form.calculate_button.setEnabled(False)
        if not self.form.error_text:
            self._validation_timer.start()

    @staticmethod
    def _same_financial_state(current: dict[str, object], saved: dict[str, object]) -> bool:
        current_fields = current.get("fields")
        saved_fields = saved.get("fields")
        if not isinstance(current_fields, dict) or not isinstance(saved_fields, dict):
            return False
        current_inputs = {
            key: value for key, value in current.items() if key not in ("fields", "notes")
        }
        saved_inputs = {
            key: value for key, value in saved.items() if key not in ("fields", "notes")
        }
        current_money = {
            key: value for key, value in current_fields.items() if key not in ("name", "color")
        }
        saved_money = {
            key: value for key, value in saved_fields.items() if key not in ("name", "color")
        }
        return current_inputs == saved_inputs and current_money == saved_money

    @staticmethod
    def _validation_message(message: str) -> tuple[str, str | None]:
        translated, field = localize_core_error(message)
        return (
            (translated, field)
            if translated != message
            else (tr("cannot_calculate", detail=message), None)
        )

    def _validate_current(self) -> None:
        if self.form.error_text:
            return
        try:
            terms, rate, plan, charges = self.form.build_inputs()
            original = self.form.export_state()
            derived = self.form.derived_state()
        except ValueError as error:
            self.form.set_external_error(str(error))
            return
        generation = self._generation

        def calculation() -> ScenarioSnapshot:
            return ScenarioSnapshot(
                original,
                derived,
                terms,
                rate,
                plan,
                charges,
                simulate(terms, rate, plan, charges=charges),
            )

        def ready(snapshot: ScenarioSnapshot) -> None:
            if generation == self._generation:
                self._preview_snapshot = snapshot
                self.form.calculate_button.setEnabled(True)

        def failed(message: str) -> None:
            if generation == self._generation:
                user_message, field = self._validation_message(message)
                self.form.set_external_error(user_message, field)

        self._run(calculation, ready, failed)

    def _calculate(self) -> None:
        if self._preview_snapshot is not None:
            self.current_snapshot = self._preview_snapshot
            self._snapshot_engine_version = None
            self.result_view.set_result(
                self._preview_snapshot.result, scenario_color=self.form.color.text()
            )
            self.tabs.setCurrentWidget(self.result_view)
            self.statusBar().showMessage(tr("calculation_ready"))
            return
        try:
            terms, rate, plan, charges = self.form.build_inputs()
            original = self.form.export_state()
            derived = self.form.derived_state()
        except ValueError as error:
            self.form.error_label.setText(str(error))
            return
        generation = self._generation
        self.form.calculate_button.setEnabled(False)

        def calculation() -> ScenarioSnapshot:
            return ScenarioSnapshot(
                original,
                derived,
                terms,
                rate,
                plan,
                charges,
                simulate(terms, rate, plan, charges=charges),
            )

        def ready(snapshot: ScenarioSnapshot) -> None:
            if generation == self._generation:
                self.current_snapshot = snapshot
                self._snapshot_engine_version = None
                self.result_view.set_result(snapshot.result, scenario_color=self.form.color.text())
                self.tabs.setCurrentWidget(self.result_view)
                self.statusBar().showMessage(tr("calculation_ready"))
            self.form.calculate_button.setEnabled(not self.form.error_text)

        def failed(message: str) -> None:
            if generation == self._generation:
                user_message, field = self._validation_message(message)
                self.form.set_external_error(user_message, field)

        self._run(calculation, ready, failed)

    def _save(self) -> None:
        snapshot = self.current_snapshot
        if snapshot is None or self._saving:
            return
        self._saving = True
        self.result_view.save_button.setEnabled(False)
        name = self.form.name.text()
        color = self.form.color.text()
        notes = self.form.notes.toPlainText()
        scenario_id = self.current_id
        engine_version = self._snapshot_engine_version if scenario_id is None else None
        save_kind: SaveKind | None = (
            None
            if scenario_id is None
            else ("metadata_only" if self._snapshot_engine_version is not None else "recalculated")
        )
        generation = self._generation

        def save() -> SavedScenario:
            return self._repository().save(
                name,
                color,
                notes,
                snapshot,
                scenario_id=scenario_id,
                engine_version=engine_version,
                save_kind=save_kind,
            )

        def saved(record: SavedScenario) -> None:
            self._saving = False
            if (
                generation == self._generation
                and self.current_id == scenario_id
                and self.current_snapshot is snapshot
            ):
                self.current_id = record.id
                self._snapshot_engine_version = record.engine_version
                self._dirty = False
                self.result_view.save_button.setEnabled(True)
            self.statusBar().showMessage(tr("scenario_saved"))
            self._refresh_history()

        def failed(message: str) -> None:
            self._saving = False
            if generation == self._generation and self.current_snapshot is snapshot:
                self.result_view.save_button.setEnabled(True)
            self.statusBar().showMessage(message)
            self.form.error_label.setText(message)

        self._run(save, saved, failed)

    def _refresh_history(self) -> None:
        self._history_sequence += 1
        sequence = self._history_sequence

        def load() -> tuple[tuple[ScenarioSummary, ...], tuple[ComparisonSet, ...]]:
            repo = self._repository()
            return repo.list_scenarios(), repo.list_comparison_sets()

        def ready(items: tuple[tuple[ScenarioSummary, ...], tuple[ComparisonSet, ...]]) -> None:
            if sequence != self._history_sequence:
                return
            scenarios, sets = items
            self.history.set_scenarios(scenarios)
            self.history.set_comparison_sets(sets)
            selected = self._sensitivity_record
            if selected is not None:
                current = next((item for item in scenarios if item.id == selected.id), None)
                if current is None:
                    self._sensitivity_sequence += 1
                    self._sensitivity_record = None
                    self.sensitivity_view.mark_unavailable(tr("scenario_missing"))
                elif current.modified_at != selected.modified_at:
                    self._sensitivity_sequence += 1
                    self._sensitivity_record = None
                    self.sensitivity_view.mark_unavailable(tr("sensitivity_reloading"))
                    self._show_sensitivity(current.id)
            if (
                self._active_comparison_ids
                and self._loaded_comparison_ids == self._active_comparison_ids
            ):
                self._compare(self._active_comparison_ids, activate=False)

        self._run(load, ready)

    def _compare(
        self,
        scenario_ids: tuple[str, ...],
        *,
        activate: bool = True,
        restored: ComparisonSet | None = None,
    ) -> None:
        if len(scenario_ids) < 2:
            return
        if activate and restored is None:
            self._set_open_sequence += 1
        self._active_comparison_ids = scenario_ids
        self._comparison_sequence += 1
        sequence = self._comparison_sequence
        history_sequence = self._history_sequence

        def load() -> tuple[tuple[SavedScenario, ...], tuple[ScenarioProjection, ...]]:
            repo = self._repository()
            records = tuple(repo.get(identifier) for identifier in scenario_ids)
            available = tuple(record for record in records if record is not None)
            return available, tuple(project_scenario(record) for record in available)

        def ready(
            loaded: tuple[tuple[SavedScenario, ...], tuple[ScenarioProjection, ...]],
        ) -> None:
            if sequence != self._comparison_sequence:
                return
            if history_sequence != self._history_sequence:
                self._compare(scenario_ids, activate=activate, restored=restored)
                return
            records, projections = loaded
            if restored is not None:
                metric, axis, visible_ids = (
                    cast(Metric, restored.metric),
                    cast(Axis, restored.axis),
                    restored.visible_ids,
                )
            elif self._loaded_comparison_ids == scenario_ids:
                metric, axis, visible_ids = self.comparison_view.current_view_state()
            else:
                metric, axis, visible_ids = None, None, None
            self._loaded_comparison_ids = scenario_ids
            self.comparison_view.set_comparison(
                records,
                projections,
                selected_ids=scenario_ids,
                metric=metric,
                axis=axis,
                visible_ids=visible_ids,
            )
            if restored is not None:
                self.comparison_view.set_name.setText(restored.name)
            if activate:
                self.tabs.setCurrentWidget(self.comparison_view)

        self._run(load, ready, lambda message: self.statusBar().showMessage(message))

    def _save_comparison_set(self, name: str, scenario_ids: tuple[str, ...]) -> None:
        metric, axis, visible_ids = self.comparison_view.current_view_state()

        def saved(_record: ComparisonSet) -> None:
            self.statusBar().showMessage(tr("comparison_set_saved"))
            self._refresh_history()

        self._run(
            lambda: self._repository().save_comparison_set(
                name, scenario_ids, metric=metric, axis=axis, visible_ids=visible_ids
            ),
            saved,
            lambda message: self.statusBar().showMessage(message),
        )

    def _open_comparison_set(self, set_id: str) -> None:
        self._set_open_sequence += 1
        sequence = self._set_open_sequence

        def ready(saved: ComparisonSet | None) -> None:
            if sequence != self._set_open_sequence:
                return
            if saved is None:
                self.statusBar().showMessage(tr("comparison_set_missing"))
            else:
                self._compare(saved.scenario_ids, restored=saved)

        def failed(message: str) -> None:
            if sequence == self._set_open_sequence:
                self.statusBar().showMessage(message)

        self._run(
            lambda: self._repository().get_comparison_set(set_id),
            ready,
            failed,
        )

    def _delete_comparison_set(self, set_id: str) -> None:
        if (
            QMessageBox.question(
                self, tr("comparison_delete_title"), tr("comparison_delete_question")
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        self._run(
            lambda: self._repository().delete_comparison_set(set_id),
            lambda _value: self._refresh_history(),
            lambda message: self.statusBar().showMessage(message),
        )

    def _set_group(self, scenario_id: str, group_name: str) -> None:
        self._run(
            lambda: self._repository().set_group(scenario_id, group_name),
            lambda _saved: self._refresh_history(),
            lambda message: self.statusBar().showMessage(message),
        )

    def _set_labels(self, scenario_id: str, labels: tuple[str, ...]) -> None:
        self._run(
            lambda: self._repository().set_labels(scenario_id, labels),
            lambda _saved: self._refresh_history(),
            lambda message: self.statusBar().showMessage(message),
        )

    def _show_sensitivity(self, scenario_id: str) -> None:
        self._sensitivity_sequence += 1
        sequence = self._sensitivity_sequence

        def ready(record: SavedScenario | None) -> None:
            if sequence != self._sensitivity_sequence:
                return
            if record is None:
                self._sensitivity_record = None
                self.sensitivity_view.mark_unavailable(tr("scenario_missing"))
                self.statusBar().showMessage(tr("scenario_missing"))
                return
            self._sensitivity_record = record
            self.sensitivity_view.set_scenario(record)
            self.tabs.setCurrentWidget(self.sensitivity_view)

        self._run(
            lambda: self._repository().get(scenario_id),
            ready,
            lambda message: self.statusBar().showMessage(message),
        )

    def _run_sensitivity(
        self, rates: tuple[Decimal, ...], monthly_extras: tuple[Decimal, ...]
    ) -> None:
        record = self._sensitivity_record
        if record is None:
            return
        self._sensitivity_sequence += 1
        sequence = self._sensitivity_sequence
        input_revision = self._sensitivity_input_revision
        self.sensitivity_view.run_button.setEnabled(False)

        def ready(grid: SensitivityGrid) -> None:
            if (
                sequence == self._sensitivity_sequence
                and input_revision == self._sensitivity_input_revision
            ):
                self.sensitivity_view.set_grid(grid)
                self.sensitivity_view.run_button.setEnabled(True)

        def failed(message: str) -> None:
            if (
                sequence == self._sensitivity_sequence
                and input_revision == self._sensitivity_input_revision
            ):
                self.sensitivity_view.show_error(message)
                self.sensitivity_view.run_button.setEnabled(True)

        self._run(
            lambda: evaluate_sensitivity(
                record.snapshot, rates=rates, monthly_extras=monthly_extras
            ),
            ready,
            failed,
        )

    def _sensitivity_inputs_changed(self) -> None:
        self._sensitivity_input_revision += 1
        if self._sensitivity_record is not None:
            self.sensitivity_view.run_button.setEnabled(True)

    def _open(self, scenario_id: str) -> None:
        if (
            self._dirty
            and QMessageBox.question(self, tr("unsaved_title"), tr("open_discard_question"))
            != QMessageBox.StandardButton.Yes
        ):
            return
        self._open_sequence += 1
        open_sequence = self._open_sequence
        generation = self._generation

        def opened(record: SavedScenario | None) -> None:
            if open_sequence != self._open_sequence:
                return
            if generation != self._generation:
                self.statusBar().showMessage(tr("open_cancelled"))
                return
            if record is None:
                self.statusBar().showMessage(tr("scenario_missing"))
                return
            self._loading = True
            try:
                self.form.load_state(
                    record.snapshot.original_inputs, record.snapshot.derived_inputs
                )
                self.form.name.setText(record.name)
                self.form.color.setText(record.color)
                self.form.notes.setPlainText(record.notes)
            except ValueError as error:
                self.statusBar().showMessage(tr("open_failed", detail=error))
                return
            finally:
                self._loading = False
            self._generation += 1
            self._validation_timer.stop()
            self._preview_snapshot = None
            self.current_id = record.id
            self.current_snapshot = record.snapshot
            self._snapshot_engine_version = record.engine_version
            self._dirty = False
            self.result_view.set_result(
                record.snapshot.result,
                engine_version=record.engine_version,
                scenario_color=record.color,
            )
            self.tabs.setCurrentWidget(self.result_view)
            self.statusBar().showMessage(tr("scenario_opened"))

        def failed(message: str) -> None:
            if open_sequence == self._open_sequence and generation == self._generation:
                self.statusBar().showMessage(tr("open_failed", detail=message))

        self._run(lambda: self._repository().get(scenario_id), opened, failed)

    def _duplicate(self, scenario_id: str) -> None:
        def duplicate() -> SavedScenario:
            repo = self._repository()
            original = repo.get(scenario_id)
            if original is None:
                raise KeyError(tr("scenario_missing"))
            return repo.duplicate(scenario_id, tr("copy_suffix", name=original.name))

        self._run(duplicate, lambda _record: self._refresh_history())

    def _delete(self, scenario_id: str) -> None:
        if (
            QMessageBox.question(self, tr("delete_title"), tr("delete_question"))
            != QMessageBox.StandardButton.Yes
        ):
            return

        def deleted(_value: object) -> None:
            if self.current_id == scenario_id:
                self.current_id = None
            self.statusBar().showMessage(tr("scenario_deleted"))
            self._refresh_history()

        self._run(lambda: self._repository().delete(scenario_id), deleted)

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._tasks:
            self.statusBar().showMessage(tr("wait_operation"))
            self._close_when_idle = True
            event.ignore()
            return
        if (
            self._dirty
            and QMessageBox.question(
                self,
                tr("unsaved_title"),
                tr("close_discard_question"),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            != QMessageBox.StandardButton.Yes
        ):
            event.ignore()
            return
        event.accept()


def create_window(db_path: Path | None = None) -> LoanSimWindow:
    """Create the Phase 2 offline window with an optional isolated database."""
    return LoanSimWindow(db_path)
