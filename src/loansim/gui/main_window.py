"""Offline single-scenario workflow connecting Qt, core, and history."""

import os
import re
from collections.abc import Callable
from copy import deepcopy
from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path
from threading import Lock
from typing import Any, Literal, cast

from PySide6.QtCore import QCoreApplication, QSize, QStandardPaths, Qt, QThreadPool, QTimer
from PySide6.QtGui import QCloseEvent, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from loansim.analysis.backtest import BacktestOutcome, run_historical_backtest
from loansim.analysis.break_even import BreakEvenGrid, evaluate_break_even_grid
from loansim.analysis.comparison import ScenarioProjection, project_scenario
from loansim.analysis.optimization import (
    SearchConstraints,
    SearchResult,
    SearchSpace,
    search_candidates,
)
from loansim.analysis.risk import HouseholdInputs
from loansim.analysis.risk_comparison import RiskComparison, compare_risk
from loansim.analysis.risk_sensitivity import RiskSensitivityGrid, evaluate_risk_sensitivity
from loansim.analysis.sensitivity import SensitivityGrid, evaluate_sensitivity
from loansim.analysis.stress import StressAdjustments, StressOutcome, evaluate_stress
from loansim.analysis.time_value import TimeValueResult, analyze_time_value
from loansim.core.amortization import simulate
from loansim.core.models import Charge, LoanTerms, OverpaymentPlan
from loansim.core.rates import FixedRate, RatePlan, VariableRate
from loansim.data.backup import (
    PRIVATE_DIR_NAME,
    backup_database,
    prepare_private_database,
    restore_database,
    validate_backup,
)
from loansim.data.codec import ScenarioSnapshot
from loansim.data.repository import (
    ComparisonSet,
    SavedScenario,
    SavedTemplate,
    SaveKind,
    ScenarioRepository,
    ScenarioSummary,
    TemplateSummary,
)
from loansim.gui.break_even_view import BreakEvenRequest, BreakEvenView
from loansim.gui.comparison_chart import Axis, Metric
from loansim.gui.comparison_view import ComparisonView
from loansim.gui.historical_view import HistoricalView
from loansim.gui.history_view import HistoryView
from loansim.gui.navigation import NAVIGATION_GROUPS, NavigationPane
from loansim.gui.optimization_view import OptimizationView
from loansim.gui.results_view import ResultsView
from loansim.gui.risk_stress_view import RiskGridRequest, RiskStressView
from loansim.gui.scenario_form import ScenarioForm
from loansim.gui.sensitivity_view import SensitivityView
from loansim.gui.strings import (
    localize_backup_error,
    localize_core_error,
    localize_template_error,
    tr,
)
from loansim.gui.template_view import TemplateView
from loansim.gui.time_value_view import TimeValueView
from loansim.gui.worker import Task
from loansim.providers.models import RateSeries
from loansim.providers.monthly import MonthlyRatePath, select_monthly_path
from loansim.reporting.document import ReportCase, ReportSection, build_report
from loansim.reporting.file import write_export
from loansim.reporting.pdf import render_pdf
from loansim.reporting.sections import (
    break_even_section,
    optimization_section,
    risk_comparison_section,
    risk_sensitivity_section,
    sensitivity_section,
    stress_section,
    time_value_section,
)
from loansim.reporting.xlsx import render_xlsx


def _default_db_path() -> Path:
    QCoreApplication.setApplicationName(tr("app_name"))
    configured = os.environ.get("LOANSIM_DATA_DIR")
    directory = (
        Path(configured)
        if configured
        else Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))
    )
    if os.name == "nt":
        return directory / PRIVATE_DIR_NAME / "history.sqlite3"
    return directory / "history.sqlite3"


class _PageTabs(QTabWidget):
    """Keep tab page APIs without the hidden tab bar imposing a window minimum."""

    def minimumSizeHint(self) -> QSize:
        if not self.tabBar().isHidden() or not self.count():
            return super().minimumSizeHint()
        return QSize(
            max(
                cast(QWidget, self.widget(index)).minimumSizeHint().width()
                for index in range(self.count())
            )
            + 4,
            max(
                cast(QWidget, self.widget(index)).minimumSizeHint().height()
                for index in range(self.count())
            )
            + 4,
        )


class LoanSimWindow(QMainWindow):
    def __init__(self, db_path: Path | None = None) -> None:
        super().__init__()
        self.setWindowTitle(tr("app_name"))
        self.resize(1100, 800)
        self.db_path = db_path or _default_db_path()
        self._legacy_data_root = (
            self.db_path.parent.parent if db_path is None and os.name == "nt" else None
        )
        self._private_location_lock = Lock()
        self._private_location_ready = False
        self.pool = QThreadPool.globalInstance()
        self._tasks: list[Task] = []
        self._generation = 0
        self._open_sequence = 0
        self._history_sequence = 0
        self._template_sequence = 0
        self._historical_sequence = 0
        self._historical_list_sequence = 0
        self._comparison_sequence = 0
        self._set_open_sequence = 0
        self._active_comparison_ids: tuple[str, ...] = ()
        self._loaded_comparison_ids: tuple[str, ...] = ()
        self._sensitivity_sequence = 0
        self._sensitivity_input_revision = 0
        self._sensitivity_record: SavedScenario | None = None
        self._time_value_sequence = 0
        self._time_value_record: SavedScenario | None = None
        self._risk_sequence = 0
        self._risk_input_revision = 0
        self._risk_sensitivity_sequence = 0
        self._risk_comparison_sequence = 0
        self._risk_comparison_input_revision = 0
        self._risk_snapshot: ScenarioSnapshot | None = None
        self._optimization_sequence = 0
        self._optimization_input_revision = 0
        self._optimization_snapshot: ScenarioSnapshot | None = None
        self._break_even_sequence = 0
        self._break_even_input_revision = 0
        self._break_even_pair: tuple[SavedScenario, SavedScenario] | None = None
        self._stress_section: ReportSection | None = None
        self._risk_grid_section: ReportSection | None = None
        self._optimization_section: ReportSection | None = None
        self._sensitivity_section: ReportSection | None = None
        self._time_value_section: ReportSection | None = None
        self._risk_comparison_section: ReportSection | None = None
        self._break_even_section: ReportSection | None = None
        self._loading = False
        self._dirty = False
        self._saving = False
        self._exporting = False
        self._close_when_idle = False
        self._restoring = False
        self._preview_snapshot: ScenarioSnapshot | None = None
        self._template_draft_pending = False
        self.current_id: str | None = None
        self.current_snapshot: ScenarioSnapshot | None = None
        self._historical_baseline: dict[str, object] | None = None
        self._snapshot_engine_version: str | None = None
        self._validation_timer = QTimer(self)
        self._validation_timer.setSingleShot(True)
        self._validation_timer.setInterval(75)
        self._validation_timer.timeout.connect(self._validate_current)

        self.tabs = _PageTabs()
        self.form = ScenarioForm()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.form)
        self.tabs.addTab(scroll, tr("tab_simulation"))
        self.result_view = ResultsView()
        self.tabs.addTab(self.result_view, tr("tab_results"))
        self.history = HistoryView()
        self.tabs.addTab(self.history, tr("tab_history"))
        self.template_view = TemplateView()
        self.tabs.addTab(self.template_view, tr("tab_templates"))
        self.historical_view = HistoricalView()
        self.tabs.addTab(self.historical_view, tr("tab_historical"))
        self.comparison_view = ComparisonView()
        self.tabs.addTab(self.comparison_view, tr("tab_comparison"))
        self.sensitivity_view = SensitivityView()
        self.tabs.addTab(self.sensitivity_view, tr("tab_sensitivity"))
        self.time_value_view = TimeValueView()
        self.tabs.addTab(self.time_value_view, tr("tab_time_value"))
        self.risk_stress_view = RiskStressView()
        self.tabs.addTab(self.risk_stress_view, tr("tab_risk"))
        self.optimization_view = OptimizationView()
        self.tabs.addTab(self.optimization_view, tr("tab_optimization"))
        self.break_even_view = BreakEvenView()
        self.tabs.addTab(self.break_even_view, tr("tab_break_even"))
        for index in range(self.tabs.count()):
            self.tabs.setTabToolTip(index, self.tabs.tabText(index))
        self.tabs.tabBar().hide()
        self.tabs.tabBar().setFixedSize(0, 0)
        self.tabs.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.tabs.setDocumentMode(True)
        self.navigation = NavigationPane()
        self.navigation.open_requested.connect(self.tabs.setCurrentIndex)
        self.tabs.currentChanged.connect(self.navigation.select_index)
        self.compact_navigation = QToolButton()
        self.compact_navigation.setObjectName("compact_navigation")
        self.compact_navigation.setText(tr("nav_menu_short"))
        self.compact_navigation.setAccessibleName(tr("nav_menu"))
        self.compact_navigation.setToolTip(tr("nav_menu"))
        self.compact_navigation.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        compact_menu = QMenu(self.compact_navigation)
        for title, indexes in NAVIGATION_GROUPS:
            compact_menu.addSection(tr(title))
            for index in indexes:
                action = compact_menu.addAction(self.tabs.tabText(index))
                action.triggered.connect(
                    lambda _checked=False, destination=index: self.tabs.setCurrentIndex(destination)
                )
        self.compact_navigation.setMenu(compact_menu)
        self.compact_navigation.hide()
        shell = QWidget()
        shell_layout = QVBoxLayout(shell)
        shell_layout.setContentsMargins(6, 6, 6, 6)
        shell_layout.setSpacing(4)
        shell_layout.addWidget(self.compact_navigation)
        body = QWidget()
        shell_layout.addWidget(body, 1)
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(8)
        body_layout.addWidget(self.navigation)
        body_layout.addWidget(self.tabs, 1)
        self.setCentralWidget(shell)
        data_menu = self.menuBar().addMenu(tr("data_menu"))
        data_menu.addAction(tr("backup_create"), self._backup_database)
        data_menu.addAction(tr("backup_restore"), self._restore_database)
        self.form.changed.connect(self._form_changed)
        self.form.calculate_button.clicked.connect(self._calculate)
        self.result_view.save_button.clicked.connect(self._save)
        self.result_view.export_pdf_button.clicked.connect(lambda: self._export_current("pdf"))
        self.result_view.export_xlsx_button.clicked.connect(lambda: self._export_current("xlsx"))
        self.result_view.risk_button.clicked.connect(self._show_risk)
        self.result_view.optimization_button.clicked.connect(self._show_optimization)
        self.history.open_requested.connect(self._open)
        self.history.duplicate_requested.connect(self._duplicate)
        self.history.delete_requested.connect(self._delete)
        self.history.compare_requested.connect(self._compare)
        self.history.group_requested.connect(self._set_group)
        self.history.labels_requested.connect(self._set_labels)
        self.history.open_set_requested.connect(self._open_comparison_set)
        self.history.delete_set_requested.connect(self._delete_comparison_set)
        self.comparison_view.save_set_requested.connect(self._save_comparison_set)
        self.comparison_view.export_pdf_button.clicked.connect(
            lambda: self._export_comparison("pdf")
        )
        self.comparison_view.export_xlsx_button.clicked.connect(
            lambda: self._export_comparison("xlsx")
        )
        self.comparison_view.break_even_requested.connect(self._show_break_even)
        self.comparison_view.risk_requested.connect(self._run_risk_comparison)
        self.comparison_view.risk_inputs_changed.connect(self._risk_comparison_inputs_changed)
        self.history.sensitivity_requested.connect(self._show_sensitivity)
        self.history.time_value_requested.connect(self._show_time_value)
        self.history.create_template_requested.connect(self._create_template)
        self.template_view.apply_requested.connect(self._apply_template)
        self.template_view.rename_requested.connect(self._rename_template)
        self.template_view.delete_requested.connect(self._delete_template)
        self.historical_view.import_requested.connect(self._import_historical)
        self.historical_view.delete_requested.connect(self._delete_historical)
        self.historical_view.run_requested.connect(self._run_historical)
        self.historical_view.changed.connect(self._historical_changed)
        self.sensitivity_view.run_requested.connect(self._run_sensitivity)
        self.sensitivity_view.inputs_changed.connect(self._sensitivity_inputs_changed)
        self.time_value_view.run_requested.connect(self._run_time_value)
        self.time_value_view.inputs_changed.connect(self._time_value_inputs_changed)
        self.time_value_view.export_pdf_button.clicked.connect(
            lambda: self._export_time_value("pdf")
        )
        self.time_value_view.export_xlsx_button.clicked.connect(
            lambda: self._export_time_value("xlsx")
        )
        self.risk_stress_view.run_requested.connect(self._run_risk)
        self.risk_stress_view.inputs_changed.connect(self._risk_inputs_changed)
        self.risk_stress_view.sensitivity_requested.connect(self._run_risk_sensitivity)
        self.optimization_view.run_requested.connect(self._run_optimization)
        self.optimization_view.inputs_changed.connect(self._optimization_inputs_changed)
        self.break_even_view.run_requested.connect(self._run_break_even)
        self.break_even_view.inputs_changed.connect(self._break_even_inputs_changed)
        self._refresh_history()
        self._refresh_templates()
        self._refresh_rate_series()

    def _sync_navigation_width(self) -> None:
        panel_width = self.navigation.preferred_width()
        page_width = max(
            cast(QWidget, self.tabs.widget(index)).minimumSizeHint().width()
            for index in range(self.tabs.count())
        )
        compact = self.width() < max(900, page_width + panel_width + 20)
        if compact:
            self.navigation.hide()
            self.navigation.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
            self.navigation.setMinimumWidth(0)
            self.navigation.setMaximumWidth(350)
            self.compact_navigation.show()
        else:
            self.compact_navigation.hide()
            self.navigation.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
            self.navigation.setFixedWidth(panel_width)
            self.navigation.show()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if hasattr(self, "compact_navigation"):
            self._sync_navigation_width()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._sync_navigation_width()

    def _repository(self) -> ScenarioRepository:
        if self._legacy_data_root is not None:
            with self._private_location_lock:
                if not self._private_location_ready:
                    prepare_private_database(self._legacy_data_root)
                    self._private_location_ready = True
        return ScenarioRepository(self.db_path)

    def _backup_database(self) -> None:
        if self._tasks or self._restoring:
            self.statusBar().showMessage(tr("wait_operation"))
            return
        if self._legacy_data_root is not None and not self._private_location_ready:
            QMessageBox.warning(self, tr("backup_error_title"), tr("backup_unavailable_migration"))
            return
        suggested = Path.home() / f"LoanSim-backup-{date.today().isoformat()}.sqlite3"
        selected, _filter = QFileDialog.getSaveFileName(
            self, tr("backup_create"), str(suggested), tr("backup_filter")
        )
        if not selected:
            return
        destination = Path(selected)
        if destination.suffix.lower() != ".sqlite3":
            QMessageBox.warning(self, tr("backup_error_title"), tr("backup_extension_error"))
            return
        if destination.exists() or destination.is_symlink():
            QMessageBox.warning(self, tr("backup_error_title"), tr("backup_exists"))
            return

        def saved(path: Path) -> None:
            self.statusBar().showMessage(tr("backup_saved", path=path))

        def failed(message: str) -> None:
            QMessageBox.warning(self, tr("backup_error_title"), localize_backup_error(message))

        self._run(lambda: backup_database(self.db_path, destination), saved, failed)

    def _restore_database(self) -> None:
        if self._tasks or self._restoring:
            self.statusBar().showMessage(tr("wait_operation"))
            return
        if self._legacy_data_root is not None and not self._private_location_ready:
            QMessageBox.warning(self, tr("backup_error_title"), tr("backup_unavailable_migration"))
            return
        selected, _filter = QFileDialog.getOpenFileName(
            self,
            tr("backup_restore"),
            str(Path.home()),
            tr("backup_filter"),
            "",
            QFileDialog.Option.DontResolveSymlinks,
        )
        if not selected:
            return
        source = Path(selected)

        def failed(message: str) -> None:
            self.setEnabled(True)
            self._restoring = False
            QMessageBox.warning(self, tr("backup_error_title"), localize_backup_error(message))

        def validated(expected_digest: str) -> None:
            if self._tasks:
                self.statusBar().showMessage(tr("wait_operation"))
                return
            if (
                QMessageBox.question(
                    self,
                    tr("restore_confirm_title"),
                    tr("restore_confirm_question"),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
            if self._tasks:
                self.statusBar().showMessage(tr("wait_operation"))
                return
            self._restoring = True
            self._validation_timer.stop()
            self.setEnabled(False)

            def restored(safety: Path) -> None:
                self.setEnabled(True)
                self._restoring = False
                self._dirty = False
                QMessageBox.information(
                    self, tr("restore_done_title"), tr("restore_done", path=safety)
                )
                self.close()

            self._run(
                lambda: restore_database(self.db_path, source, expected_digest=expected_digest),
                restored,
                failed,
            )

        self._run(lambda: validate_backup(source), validated, failed)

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
                if any(
                    marker in message
                    for marker in (
                        "private migration",
                        "private database path",
                        "private data directory",
                        "current Windows user",
                        "could not restrict",
                        "could not read file owner",
                    )
                ):
                    message = localize_backup_error(message)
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

    def _historical_changed(self) -> None:
        self._historical_sequence += 1
        self.historical_view.selected_table.setRowCount(0)
        self.historical_view.run_button.setEnabled(self.historical_view.series_combo.count() > 0)

    def _refresh_rate_series(self, *, selected: str | None = None) -> None:
        self._historical_list_sequence += 1
        sequence = self._historical_list_sequence

        def ready(series: tuple[RateSeries, ...]) -> None:
            if sequence == self._historical_list_sequence:
                self.historical_view.set_series(series, selected=selected)

        def failed(message: str) -> None:
            if sequence == self._historical_list_sequence:
                self.historical_view.show_error(message)

        self._run(
            lambda: self._repository().list_rate_series(),
            ready,
            failed,
        )

    def _import_historical(self) -> None:
        selected, _filter = QFileDialog.getOpenFileName(
            self, tr("historical_import"), "", tr("historical_csv_filter")
        )
        if not selected:
            return
        self._historical_changed()
        self.historical_view.import_button.setEnabled(False)

        def import_file() -> RateSeries:
            return self._repository().import_rate_series(Path(selected).read_bytes())

        def ready(series: RateSeries) -> None:
            self.historical_view.import_button.setEnabled(True)
            self.historical_view.message.setText(
                tr("historical_imported", hash=series.content_sha256)
            )
            self._refresh_rate_series(selected=series.content_sha256)

        def failed(message: str) -> None:
            self.historical_view.import_button.setEnabled(True)
            self.historical_view.show_error(message)

        self._run(import_file, ready, failed)

    def _delete_historical(self, digest: str) -> None:
        if (
            QMessageBox.question(
                self, tr("historical_delete_title"), tr("historical_delete_question")
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        self._historical_changed()
        self.historical_view.delete_button.setEnabled(False)

        def deleted(_value: object) -> None:
            self.historical_view.message.setText(tr("historical_deleted"))
            self._refresh_rate_series()

        def failed(message: str) -> None:
            self.historical_view.delete_button.setEnabled(True)
            if "linked to a saved template" in message:
                message = tr("historical_template_linked")
            elif "linked to a saved scenario" in message:
                message = tr("historical_linked")
            self.historical_view.show_error(message)

        self._run(lambda: self._repository().delete_rate_series(digest), deleted, failed)

    @staticmethod
    def _historical_form_state(
        original: dict[str, object], path: MonthlyRatePath, start_date: date
    ) -> dict[str, object]:
        state = deepcopy(original)
        fields = cast(dict[str, str], state["fields"])
        first = path.rate_plan.observations[0]
        fields.update(
            {
                "start_date": start_date.isoformat(),
                "nominal_annual": str(first.index_annual + path.rate_plan.margin),
                "index_annual": str(first.index_annual),
                "margin": str(path.rate_plan.margin),
                "index_name": path.rate_plan.index_name,
                "as_of_date": path.rate_plan.as_of_date.isoformat(),
            }
        )
        locks = cast(list[str], state["locks"])
        for key in ("nominal_annual", "index_annual", "margin"):
            if key not in locks:
                locks.append(key)
        state["rate_type"] = "variable"
        state["rate_path"] = [
            [
                str(point.period),
                str(point.index_annual),
                point.kind,
                point.source_name,
                point.observed_on.isoformat() if point.observed_on else "",
                point.published_on.isoformat() if point.published_on else "",
            ]
            for point in path.rate_plan.observations
        ]
        return state

    def _run_historical(self, digest: str, start_text: str) -> None:
        if self._dirty and (
            QMessageBox.question(self, tr("unsaved_title"), tr("open_discard_question"))
            != QMessageBox.StandardButton.Yes
        ):
            return
        try:
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", start_text) is None:
                raise ValueError(tr("historical_start_date"))
            start_date = date.fromisoformat(start_text)
            margin = self.form.historical_margin()
            terms, _rate, overpayments, charges = self.form.build_inputs(
                rate_override=FixedRate(Decimal("0")), start_date_override=start_date
            )
            original = self.form.export_state()
        except ValueError as error:
            self.historical_view.show_error(str(error))
            return
        self._historical_sequence += 1
        sequence = self._historical_sequence
        generation = self._generation
        self.historical_view.run_button.setEnabled(False)

        def calculate() -> tuple[BacktestOutcome, MonthlyRatePath]:
            series = self._repository().get_rate_series(digest)
            if series is None:
                raise ValueError("rate-series version is missing")
            path = select_monthly_path(
                series,
                start_date=start_date,
                term_months=terms.term_months,
                margin=margin,
                as_of_date=date.today(),
            )
            outcome = run_historical_backtest(
                terms,
                path.rate_plan,
                overpayments,
                charges,
                original_inputs=self._historical_form_state(original, path, start_date),
                derived_inputs={},
                series_sha256=path.series_sha256,
                source_verified=path.source_verified,
                source_classifications=tuple(
                    point.kind.value for point in path.selected_observations
                ),
                mapping_assumption=path.assumption,
            )
            return outcome, path

        def ready(value: tuple[BacktestOutcome, MonthlyRatePath]) -> None:
            if sequence == self._historical_sequence:
                self.historical_view.run_button.setEnabled(True)
            if sequence != self._historical_sequence or generation != self._generation:
                return
            outcome, path = value
            prior_state = self.form.export_state()
            prior_derived = self.form.derived_state()
            self._loading = True
            try:
                self.form.load_state(outcome.snapshot.original_inputs)
                restored = self.form.build_inputs()
                if restored != (
                    outcome.snapshot.terms,
                    outcome.snapshot.rate_plan,
                    outcome.snapshot.overpayments,
                    outcome.snapshot.charges,
                ):
                    raise ValueError("historical form does not reproduce saved inputs")
                snapshot = replace(
                    outcome.snapshot,
                    original_inputs={
                        **self.form.export_state(),
                        "historical_series_sha256": path.series_sha256,
                        "historical_backtest": outcome.snapshot.original_inputs[
                            "historical_backtest"
                        ],
                    },
                    derived_inputs=self.form.derived_state(),
                )
            except ValueError as error:
                self.form.load_state(prior_state, prior_derived)
                self.historical_view.show_error(str(error))
                return
            finally:
                self._loading = False
                self.historical_view.run_button.setEnabled(True)
            self._generation += 1
            self._validation_timer.stop()
            self._preview_snapshot = None
            self._clear_current_analysis()
            self.current_id = None
            self.current_snapshot = snapshot
            self._historical_baseline = snapshot.original_inputs
            self._snapshot_engine_version = None
            self._dirty = True
            self.result_view.set_result(
                snapshot.result,
                scenario_color=self.form.color.text(),
                scenario_name=self.form.name.text(),
            )
            self.historical_view.show_selected(path.selected_observations)
            self.historical_view.message.setText(
                tr(
                    "historical_ready",
                    historical=outcome.historical_months,
                    future=outcome.future_constant_months,
                )
            )
            self.tabs.setCurrentWidget(self.result_view)

        def failed(message: str) -> None:
            if sequence == self._historical_sequence:
                self.historical_view.run_button.setEnabled(True)
                if generation != self._generation:
                    return
                if message.startswith("no rate published"):
                    message = tr("historical_missing", detail=message)
                elif "older than 31 days" in message:
                    message = tr("historical_stale", detail=message)
                self.historical_view.show_error(message)

        self._run(calculate, ready, failed)

    def _clear_current_analysis(self) -> None:
        self._stress_section = None
        self._risk_grid_section = None
        self._optimization_section = None
        self._risk_snapshot = None
        self._risk_sequence += 1
        self.risk_stress_view.clear_scenario()
        self._optimization_snapshot = None
        self._optimization_sequence += 1
        self.optimization_view.clear_scenario()

    def _form_changed(self) -> None:
        if self._loading:
            return
        self._generation += 1
        self._dirty = True
        self._validation_timer.stop()
        original = self.form.export_state()
        if self._historical_baseline is not None and not self._same_historical_rate_state(
            original, self._historical_baseline
        ):
            self._loading = True
            try:
                self.form.make_rate_path_hypothetical()
            finally:
                self._loading = False
            self._historical_baseline = None
            original = self.form.export_state()
            self.historical_view.selected_table.setRowCount(0)
            self.historical_view.message.setText(tr("historical_detached"))
        snapshot = self.current_snapshot or self._preview_snapshot
        if snapshot is not None and self._same_financial_state(original, snapshot.original_inputs):
            provenance = {
                key: value
                for key, value in snapshot.original_inputs.items()
                if key in ("historical_series_sha256", "historical_backtest")
            }
            updated = replace(snapshot, original_inputs={**original, **provenance})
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
            self.result_view.set_scenario_name(self.form.name.text())
            self.result_view.save_button.setEnabled(
                valid and self.current_snapshot is not None and not self._saving
            )
            self.form.calculate_button.setEnabled(valid)
            if valid:
                self.result_view.chart.set_color(self.form.color.text())
            return
        self._preview_snapshot = None
        self.current_snapshot = None
        self._clear_current_analysis()
        self._snapshot_engine_version = None
        self.result_view.invalidate()
        self.form.calculate_button.setEnabled(False)
        if not self.form.error_text:
            self._validation_timer.start()

    @staticmethod
    def _same_historical_rate_state(current: dict[str, object], saved: dict[str, object]) -> bool:
        if current.get("rate_type") != saved.get("rate_type") or current.get(
            "rate_path"
        ) != saved.get("rate_path"):
            return False
        current_fields = current.get("fields")
        saved_fields = saved.get("fields")
        if not isinstance(current_fields, dict) or not isinstance(saved_fields, dict):
            return False
        return all(
            current_fields.get(key) == saved_fields.get(key)
            for key in (
                "start_date",
                "term_months",
                "nominal_annual",
                "index_annual",
                "margin",
                "index_name",
                "as_of_date",
            )
        )

    @staticmethod
    def _calculate_form_snapshot(
        original: dict[str, object],
        derived: dict[str, object],
        terms: LoanTerms,
        rate: RatePlan,
        plan: OverpaymentPlan,
        charges: tuple[Charge, ...],
        historical_baseline: dict[str, object] | None,
    ) -> ScenarioSnapshot:
        if historical_baseline is not None:
            if not isinstance(rate, VariableRate):
                raise ValueError("historical rate path is invalid")
            details = cast(dict[str, object], historical_baseline["historical_backtest"])
            return run_historical_backtest(
                terms,
                rate,
                plan,
                charges,
                original_inputs=original,
                derived_inputs=derived,
                series_sha256=cast(str, historical_baseline["historical_series_sha256"]),
                source_verified=cast(bool, details["source_verified"]),
                source_classifications=tuple(cast(list[str], details["source_classifications"])),
                mapping_assumption=cast(str, details["mapping_assumption"]),
            ).snapshot
        return ScenarioSnapshot(
            original,
            derived,
            terms,
            rate,
            plan,
            charges,
            simulate(terms, rate, plan, charges=charges),
        )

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
            key: value
            for key, value in saved.items()
            if key not in ("fields", "notes", "historical_series_sha256", "historical_backtest")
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
        if self._template_draft_pending:
            self._preview_snapshot = None
            self.form.calculate_button.setEnabled(True)
            return
        generation = self._generation
        historical_baseline = self._historical_baseline

        def calculation() -> ScenarioSnapshot:
            return self._calculate_form_snapshot(
                original, derived, terms, rate, plan, charges, historical_baseline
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
                self._preview_snapshot.result,
                scenario_color=self.form.color.text(),
                scenario_name=self.form.name.text(),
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
        historical_baseline = self._historical_baseline
        self.form.calculate_button.setEnabled(False)

        def calculation() -> ScenarioSnapshot:
            return self._calculate_form_snapshot(
                original, derived, terms, rate, plan, charges, historical_baseline
            )

        def ready(snapshot: ScenarioSnapshot) -> None:
            if generation == self._generation:
                self._template_draft_pending = False
                self.current_snapshot = snapshot
                self._snapshot_engine_version = None
                self.result_view.set_result(
                    snapshot.result,
                    scenario_color=self.form.color.text(),
                    scenario_name=self.form.name.text(),
                )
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

    def _set_export_busy(self, busy: bool) -> None:
        self._exporting = busy
        self.result_view.export_pdf_button.setEnabled(
            not busy and self.current_snapshot is not None
        )
        self.result_view.export_xlsx_button.setEnabled(
            not busy and self.current_snapshot is not None
        )
        self.comparison_view.set_export_enabled(not busy)
        self.time_value_view.set_export_enabled(not busy)

    def _export_report(
        self,
        output_format: Literal["pdf", "xlsx"],
        cases_factory: Callable[[], tuple[ReportCase, ...]],
        sections: tuple[ReportSection, ...] = (),
    ) -> None:
        if self._exporting:
            return
        extension = f".{output_format}"
        filter_text = tr(f"export_{output_format}_filter")
        selected, _filter = QFileDialog.getSaveFileName(
            self,
            tr(f"export_{output_format}"),
            str(Path.home() / f"LoanSim-raport{extension}"),
            filter_text,
        )
        if not selected:
            return
        destination = Path(selected)
        if not destination.suffix:
            destination = destination.with_suffix(extension)
        elif destination.suffix.lower() != extension:
            QMessageBox.warning(
                self,
                tr("export_error_title"),
                tr("export_extension_error", extension=extension),
            )
            return
        replace_existing = False
        if destination.exists() or destination.is_symlink():
            replace_existing = (
                QMessageBox.question(
                    self,
                    tr("export_replace_title"),
                    tr("export_replace_question"),
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                == QMessageBox.StandardButton.Yes
            )
            if not replace_existing:
                return
        generated_at = datetime.now().astimezone()
        self._set_export_busy(True)

        def export() -> Path:
            document = build_report(cases_factory(), generated_at, sections=sections)
            payload = render_pdf(document) if output_format == "pdf" else render_xlsx(document)
            write_export(destination, payload, replace_existing=replace_existing)
            return destination

        def saved(path: Path) -> None:
            self._set_export_busy(False)
            self.statusBar().showMessage(tr("export_success", path=path))

        def failed(message: str) -> None:
            self._set_export_busy(False)
            self.statusBar().showMessage(message)
            QMessageBox.warning(self, tr("export_error_title"), message)

        self._run(export, saved, failed)

    def _export_current(self, output_format: Literal["pdf", "xlsx"]) -> None:
        snapshot = self.current_snapshot
        if snapshot is None or self.form.error_text:
            return
        saved_id = self.current_id if not self._dirty else None
        name = self.form.name.text()
        color = self.form.color.text()
        notes = self.form.notes.toPlainText()
        engine_version = self._snapshot_engine_version or version("loansim")

        def cases() -> tuple[ReportCase, ...]:
            if saved_id is not None:
                saved = self._repository().get(saved_id)
                if saved is None or saved.snapshot != snapshot:
                    raise ValueError(tr("export_stale_scenario"))
                return (ReportCase.from_saved(saved),)
            return (ReportCase(name, color, snapshot, engine_version, notes=notes),)

        sections = tuple(
            section
            for section in (
                self._stress_section,
                self._risk_grid_section,
                self._optimization_section,
                self._sensitivity_section,
            )
            if section is not None
        )
        self._export_report(output_format, cases, sections)

    def _export_comparison(self, output_format: Literal["pdf", "xlsx"]) -> None:
        if self._exporting:
            return
        try:
            selected = self.comparison_view.export_records()
        except ValueError:
            return

        def cases() -> tuple[ReportCase, ...]:
            repository = self._repository()
            records = tuple(repository.get(record.id) for record in selected)
            if any(
                current is None
                or current.modified_at != shown.modified_at
                or current.snapshot != shown.snapshot
                for current, shown in zip(records, selected, strict=True)
            ):
                raise ValueError(tr("export_stale_comparison"))
            return tuple(ReportCase.from_saved(record) for record in records if record is not None)

        selected_break_even = self._break_even_section
        if (
            selected_break_even is not None
            and self.break_even_view.slice_selector.currentIndex() >= 0
        ):
            selected_break_even = replace(
                selected_break_even,
                assumptions=selected_break_even.assumptions
                + (
                    "Wybrany przekrój: "
                    + self.break_even_view.slice_selector.currentText()
                    + "; "
                    + self.break_even_view.crossings_label.text(),
                ),
            )
        sections = tuple(
            section
            for section in (self._risk_comparison_section, selected_break_even)
            if section is not None
        )
        self._export_report(output_format, cases, sections)

    def _export_time_value(self, output_format: Literal["pdf", "xlsx"]) -> None:
        record = self._time_value_record
        section = self._time_value_section
        if record is None or section is None:
            return

        def cases() -> tuple[ReportCase, ...]:
            current = self._repository().get(record.id)
            if (
                current is None
                or current.modified_at != record.modified_at
                or current.snapshot != record.snapshot
            ):
                raise ValueError(tr("export_stale_scenario"))
            return (ReportCase.from_saved(current),)

        self._export_report(output_format, cases, (section,))

    def _refresh_history(self) -> None:
        refresh_pair = self._break_even_pair
        refresh_grid = None
        refresh_input_revision = self._break_even_input_revision
        if refresh_pair is not None:
            self._break_even_sequence += 1
            refresh_grid = self.break_even_view.pause_for_history_refresh()
        self._history_sequence += 1
        sequence = self._history_sequence

        def restore_break_even() -> None:
            if refresh_pair is None or self._break_even_pair != refresh_pair:
                return
            if (
                refresh_grid is not None
                and refresh_input_revision == self._break_even_input_revision
            ):
                self.break_even_view.set_grid(refresh_grid)
            else:
                self.break_even_view.resume_after_history_refresh()

        def load() -> tuple[tuple[ScenarioSummary, ...], tuple[ComparisonSet, ...]]:
            repo = self._repository()
            return repo.list_scenarios(), repo.list_comparison_sets()

        def ready(items: tuple[tuple[ScenarioSummary, ...], tuple[ComparisonSet, ...]]) -> None:
            if sequence != self._history_sequence:
                return
            scenarios, sets = items
            self.history.set_scenarios(scenarios)
            self.history.set_comparison_sets(sets)
            if refresh_pair is not None and self._break_even_pair == refresh_pair:
                if any(
                    (current := next((item for item in scenarios if item.id == saved.id), None))
                    is None
                    or current.modified_at != saved.modified_at
                    for saved in refresh_pair
                ):
                    self._break_even_sequence += 1
                    self._break_even_pair = None
                    self.break_even_view.clear_pair()
                else:
                    restore_break_even()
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
            time_value_selected = self._time_value_record
            if time_value_selected is not None:
                current = next(
                    (item for item in scenarios if item.id == time_value_selected.id), None
                )
                if current is None:
                    self._time_value_sequence += 1
                    self._time_value_record = None
                    self._time_value_section = None
                    self.time_value_view.mark_unavailable(tr("scenario_missing"))
                elif current.modified_at != time_value_selected.modified_at:
                    self._show_time_value(current.id)
            if (
                self._active_comparison_ids
                and self._loaded_comparison_ids == self._active_comparison_ids
            ):
                self._compare(self._active_comparison_ids, activate=False)

        def failed(message: str) -> None:
            if sequence == self._history_sequence:
                restore_break_even()
                self.statusBar().showMessage(message)
                self.form.error_label.setText(message)

        self._run(load, ready, failed)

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
        self._sensitivity_section = None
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
                self._sensitivity_section = sensitivity_section(record, grid)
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
        self._sensitivity_section = None
        self._sensitivity_input_revision += 1
        if self._sensitivity_record is not None:
            self.sensitivity_view.run_button.setEnabled(True)

    def _show_time_value(self, scenario_id: str) -> None:
        self._time_value_sequence += 1
        sequence = self._time_value_sequence
        self._time_value_record = None
        self._time_value_section = None
        self.time_value_view.mark_unavailable(tr("time_value_loading"))

        def ready(record: SavedScenario | None) -> None:
            if sequence != self._time_value_sequence:
                return
            if record is None:
                self.time_value_view.mark_unavailable(tr("scenario_missing"))
                return
            self._time_value_record = record
            self.time_value_view.set_scenario(record)
            self.tabs.setCurrentWidget(self.time_value_view)

        def failed(message: str) -> None:
            if sequence == self._time_value_sequence:
                self.time_value_view.mark_unavailable(tr("time_value_analysis_failed"))
                self.statusBar().showMessage(message)

        self._run(lambda: self._repository().get(scenario_id), ready, failed)

    def _run_time_value(self, inflation: Decimal, discount: Decimal) -> None:
        record = self._time_value_record
        if record is None:
            return
        self._time_value_sequence += 1
        sequence = self._time_value_sequence
        self._time_value_section = None
        self.time_value_view.run_button.setEnabled(False)

        def ready(outcome: TimeValueResult) -> None:
            if sequence == self._time_value_sequence and self._time_value_record is record:
                self.time_value_view.set_result(outcome)
                self._time_value_section = time_value_section(record, outcome)
                self.time_value_view.run_button.setEnabled(True)

        def failed(message: str) -> None:
            if sequence == self._time_value_sequence and self._time_value_record is record:
                self.time_value_view.show_error(message)
                self.time_value_view.run_button.setEnabled(True)

        self._run(
            lambda: analyze_time_value(
                record.snapshot, inflation_annual=inflation, discount_annual=discount
            ),
            ready,
            failed,
        )

    def _time_value_inputs_changed(self) -> None:
        self._time_value_sequence += 1
        self._time_value_section = None
        if self._time_value_record is not None:
            self.time_value_view.run_button.setEnabled(True)

    def _show_risk(self) -> None:
        snapshot = self.current_snapshot
        if snapshot is None:
            return
        self._risk_sequence += 1
        self._stress_section = None
        self._risk_grid_section = None
        self._risk_snapshot = snapshot
        self.risk_stress_view.set_scenario(snapshot, self.form.name.text())
        self.tabs.setCurrentWidget(self.risk_stress_view)

    def _run_risk(self, household: HouseholdInputs, changes: StressAdjustments) -> None:
        snapshot = self._risk_snapshot
        if snapshot is None:
            return
        self._risk_sequence += 1
        sequence = self._risk_sequence
        revision = self._risk_input_revision
        self.risk_stress_view.run_button.setEnabled(False)

        def ready(outcome: StressOutcome) -> None:
            if (
                sequence == self._risk_sequence
                and revision == self._risk_input_revision
                and snapshot is self._risk_snapshot
            ):
                self.risk_stress_view.set_outcome(outcome)
                self._stress_section = stress_section(snapshot, household, changes, outcome)

        def failed(message: str) -> None:
            if (
                sequence == self._risk_sequence
                and revision == self._risk_input_revision
                and snapshot is self._risk_snapshot
            ):
                self.risk_stress_view.show_error(message)

        self._run(lambda: evaluate_stress(snapshot, household, changes), ready, failed)

    def _risk_inputs_changed(self) -> None:
        self._stress_section = None
        self._risk_grid_section = None
        self._risk_input_revision += 1
        if self._risk_snapshot is not None:
            self.risk_stress_view.run_button.setEnabled(True)

    def _risk_comparison_inputs_changed(self) -> None:
        self._risk_comparison_section = None
        self._risk_comparison_input_revision += 1

    def _run_risk_comparison(
        self, records: tuple[SavedScenario, ...], household: HouseholdInputs
    ) -> None:
        self._risk_comparison_sequence += 1
        sequence = self._risk_comparison_sequence
        revision = self._risk_comparison_input_revision
        comparison_sequence = self._comparison_sequence
        self.comparison_view.risk_comparison_button.setEnabled(False)

        def ready(comparison: RiskComparison) -> None:
            if (
                sequence == self._risk_comparison_sequence
                and revision == self._risk_comparison_input_revision
                and comparison_sequence == self._comparison_sequence
            ):
                self.comparison_view.set_risk_comparison(comparison)
                self._risk_comparison_section = risk_comparison_section(
                    records, household, comparison
                )

        def failed(message: str) -> None:
            if (
                sequence == self._risk_comparison_sequence
                and revision == self._risk_comparison_input_revision
                and comparison_sequence == self._comparison_sequence
            ):
                self.comparison_view.show_risk_error(message)

        self._run(lambda: compare_risk(records, household), ready, failed)

    def _run_risk_sensitivity(self, request: RiskGridRequest) -> None:
        snapshot = self._risk_snapshot
        if snapshot is None:
            return
        self._risk_sensitivity_sequence += 1
        sequence = self._risk_sensitivity_sequence
        revision = self._risk_input_revision
        self.risk_stress_view.sensitivity_button.setEnabled(False)

        def ready(grid: RiskSensitivityGrid) -> None:
            if (
                sequence == self._risk_sensitivity_sequence
                and revision == self._risk_input_revision
                and snapshot is self._risk_snapshot
            ):
                self.risk_stress_view.set_sensitivity_grid(grid)
                self._risk_grid_section = risk_sensitivity_section(snapshot, request, grid)

        def failed(message: str) -> None:
            if (
                sequence == self._risk_sensitivity_sequence
                and revision == self._risk_input_revision
                and snapshot is self._risk_snapshot
            ):
                self.risk_stress_view.show_sensitivity_error(message)

        self._run(
            lambda: evaluate_risk_sensitivity(
                snapshot,
                request.household,
                request.adjustments,
                controls=request.controls,
                first_index=request.first_index,
                second_index=request.second_index,
                first_values=request.first_values,
                second_values=request.second_values,
            ),
            ready,
            failed,
        )

    def _show_optimization(self) -> None:
        snapshot = self.current_snapshot
        if snapshot is None:
            return
        self._optimization_sequence += 1
        self._optimization_section = None
        sequence = self._optimization_sequence
        self._optimization_snapshot = snapshot
        name = self.form.name.text()
        self.tabs.setCurrentWidget(self.optimization_view)
        self.optimization_view.run_button.setEnabled(False)

        def load_plans() -> tuple[tuple[str, RatePlan], ...]:
            repo = self._repository()
            choices: list[tuple[str, RatePlan]] = [
                (tr("optimization_current_plan"), snapshot.rate_plan)
            ]
            for item in repo.list_scenarios():
                record = repo.get(item.id)
                if record is not None and all(
                    record.snapshot.rate_plan != plan for _label, plan in choices
                ):
                    choices.append((record.name, record.snapshot.rate_plan))
            return tuple(choices)

        def ready(choices: tuple[tuple[str, RatePlan], ...]) -> None:
            if sequence == self._optimization_sequence and snapshot is self._optimization_snapshot:
                self.optimization_view.set_scenario(snapshot, name, choices)

        def failed(message: str) -> None:
            if sequence == self._optimization_sequence and snapshot is self._optimization_snapshot:
                self.optimization_view.show_error(message)

        self._run(load_plans, ready, failed)

    def _run_optimization(self, space: SearchSpace, limits: SearchConstraints) -> None:
        snapshot = self._optimization_snapshot
        if snapshot is None:
            return
        self._optimization_sequence += 1
        sequence = self._optimization_sequence
        revision = self._optimization_input_revision
        self.optimization_view.run_button.setEnabled(False)

        def ready(result: SearchResult) -> None:
            if (
                sequence == self._optimization_sequence
                and revision == self._optimization_input_revision
                and snapshot is self._optimization_snapshot
            ):
                self.optimization_view.set_result(result)
                self._optimization_section = optimization_section(snapshot, space, limits, result)

        def failed(message: str) -> None:
            if (
                sequence == self._optimization_sequence
                and revision == self._optimization_input_revision
                and snapshot is self._optimization_snapshot
            ):
                self.optimization_view.show_error(message)

        self._run(lambda: search_candidates(snapshot, space, limits), ready, failed)

    def _optimization_inputs_changed(self) -> None:
        self._optimization_section = None
        self._optimization_input_revision += 1

    def _show_break_even(self, fixed: SavedScenario, variable: SavedScenario) -> None:
        self._break_even_section = None
        self._break_even_sequence += 1
        self._break_even_pair = fixed, variable
        self.break_even_view.set_pair(fixed, variable)
        self.tabs.setCurrentWidget(self.break_even_view)

    def _run_break_even(self, options: BreakEvenRequest) -> None:
        pair = self._break_even_pair
        if pair is None:
            return
        self._break_even_sequence += 1
        sequence = self._break_even_sequence
        revision = self._break_even_input_revision
        self.break_even_view.run_button.setEnabled(False)

        def ready(grid: BreakEvenGrid) -> None:
            if (
                sequence == self._break_even_sequence
                and revision == self._break_even_input_revision
                and pair == self._break_even_pair
            ):
                self.break_even_view.set_grid(grid)
                self._break_even_section = break_even_section(pair, options, grid)

        def failed(message: str) -> None:
            if (
                sequence == self._break_even_sequence
                and revision == self._break_even_input_revision
                and pair == self._break_even_pair
            ):
                self.break_even_view.show_error(message)

        self._run(
            lambda: evaluate_break_even_grid(
                *pair,
                controls=options.controls,
                first_index=options.first_index,
                second_index=options.second_index,
                first_values=options.first_values,
                second_values=options.second_values,
                near_tolerance=options.near_tolerance,
            ),
            ready,
            failed,
        )

    def _break_even_inputs_changed(self) -> None:
        self._break_even_section = None
        self._break_even_input_revision += 1

    def _refresh_templates(self) -> None:
        self._template_sequence += 1
        sequence = self._template_sequence

        def loaded(templates: tuple[TemplateSummary, ...]) -> None:
            if sequence == self._template_sequence:
                self.template_view.set_templates(templates)

        def failed(message: str) -> None:
            if sequence == self._template_sequence:
                self.statusBar().showMessage(tr("template_list_failed"))

        self._run(lambda: self._repository().list_templates(), loaded, failed)

    def _prompt_template_name(self) -> str | None:
        name, accepted = QInputDialog.getText(
            self, tr("template_name_title"), tr("template_name_prompt")
        )
        if not accepted:
            return None
        normalized = name.strip()
        if not normalized or len(normalized) > 80:
            self.statusBar().showMessage(tr("template_name_invalid"))
            return None
        return normalized

    def _create_template(self, scenario_id: str) -> None:
        name = self._prompt_template_name()
        if name is None:
            return

        def created(_template: SavedTemplate) -> None:
            self.statusBar().showMessage(tr("template_created"))
            self._refresh_templates()

        self._run(
            lambda: self._repository().create_template(scenario_id, name),
            created,
            lambda message: self.statusBar().showMessage(
                tr("template_create_failed", detail=localize_template_error(message))
            ),
        )

    def _apply_template(self, template_id: str) -> None:
        if (
            self._dirty
            and QMessageBox.question(self, tr("unsaved_title"), tr("open_discard_question"))
            != QMessageBox.StandardButton.Yes
        ):
            return
        self._open_sequence += 1
        sequence = self._open_sequence
        generation = self._generation

        def loaded(template: SavedTemplate | None) -> None:
            if sequence != self._open_sequence or generation != self._generation:
                return
            if template is None:
                self.statusBar().showMessage(tr("template_missing"))
                return
            self._loading = True
            try:
                self.form.load_state(template.inputs.original_inputs)
            except ValueError as error:
                self.statusBar().showMessage(
                    tr("template_open_failed", detail=localize_template_error(str(error)))
                )
                return
            finally:
                self._loading = False
            self._generation += 1
            self._validation_timer.stop()
            self._preview_snapshot = None
            self._template_draft_pending = True
            self._clear_current_analysis()
            self.current_id = None
            self.current_snapshot = None
            self._historical_baseline = (
                template.inputs.original_inputs if template.rate_series_sha256 is not None else None
            )
            self._snapshot_engine_version = None
            self._dirty = True
            self.result_view.clear_result()
            self.form.calculate_button.setEnabled(False)
            if not self.form.error_text:
                self._validation_timer.start()
            self.tabs.setCurrentIndex(0)
            self.statusBar().showMessage(tr("template_applied"))

        def failed(message: str) -> None:
            if sequence == self._open_sequence and generation == self._generation:
                self.statusBar().showMessage(
                    tr("template_open_failed", detail=localize_template_error(message))
                )

        self._run(lambda: self._repository().get_template(template_id), loaded, failed)

    def _rename_template(self, template_id: str) -> None:
        name = self._prompt_template_name()
        if name is None:
            return
        self._run(
            lambda: self._repository().rename_template(template_id, name),
            lambda _template: self._refresh_templates(),
            lambda message: self.statusBar().showMessage(
                tr("template_rename_failed", detail=localize_template_error(message))
            ),
        )

    def _delete_template(self, template_id: str) -> None:
        if (
            QMessageBox.question(self, tr("template_delete_title"), tr("template_delete_question"))
            != QMessageBox.StandardButton.Yes
        ):
            return

        def deleted(_value: object) -> None:
            self.statusBar().showMessage(tr("template_deleted"))
            self._refresh_templates()

        self._run(
            lambda: self._repository().delete_template(template_id),
            deleted,
            lambda message: self.statusBar().showMessage(
                tr("template_delete_failed", detail=localize_template_error(message))
            ),
        )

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
            self._template_draft_pending = False
            self._clear_current_analysis()
            self.current_id = record.id
            self.current_snapshot = record.snapshot
            self._historical_baseline = (
                record.snapshot.original_inputs
                if "historical_series_sha256" in record.snapshot.original_inputs
                else None
            )
            self._snapshot_engine_version = record.engine_version
            self._dirty = False
            self.result_view.set_result(
                record.snapshot.result,
                engine_version=record.engine_version,
                scenario_color=record.color,
                scenario_name=record.name,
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
