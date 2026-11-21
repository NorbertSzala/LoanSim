"""Editable two-parameter fixed/variable cost grid and sampled slices."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from loansim.analysis.break_even import BreakEvenGrid, slice_crossings
from loansim.analysis.stress import RateControl
from loansim.core.models import require_money
from loansim.core.rates import rate_schedule
from loansim.data.repository import SavedScenario
from loansim.gui.rate_path_editor import RatePathEditor
from loansim.gui.strings import tr


@dataclass(frozen=True, slots=True)
class BreakEvenRequest:
    controls: tuple[RateControl, ...]
    first_index: int
    second_index: int
    first_values: tuple[Decimal, ...]
    second_values: tuple[Decimal, ...]
    near_tolerance: Decimal | None


class BreakEvenView(QWidget):
    """Expose exact rate controls, sampled cost differences, and all slice crossings."""

    run_requested = Signal(object)
    inputs_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._fixed: SavedScenario | None = None
        self._variable: SavedScenario | None = None
        self._grid: BreakEvenGrid | None = None
        self._paused_grid: BreakEvenGrid | None = None
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        self.pair_label = QLabel(tr("break_even_choose_pair"))
        layout.addWidget(self.pair_label)
        self.notice = QLabel(tr("break_even_assumption"))
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        self.path_editor = RatePathEditor()
        layout.addWidget(self.path_editor)
        fields = QFormLayout()
        self.first_control = QComboBox()
        self.second_control = QComboBox()
        self.first_axis_input = QLineEdit()
        self.second_axis_input = QLineEdit()
        self.tolerance_input = QLineEdit()
        fields.addRow(tr("break_even_first_control"), self.first_control)
        fields.addRow(tr("break_even_first_axis"), self.first_axis_input)
        fields.addRow(tr("break_even_second_control"), self.second_control)
        fields.addRow(tr("break_even_second_axis"), self.second_axis_input)
        fields.addRow(tr("break_even_tolerance"), self.tolerance_input)
        layout.addLayout(fields)
        self.cell_count = QLabel("")
        layout.addWidget(self.cell_count)
        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)
        self.run_button = QPushButton(tr("break_even_run"))
        self.run_button.setEnabled(False)
        layout.addWidget(self.run_button)
        self.grid_table = QTableWidget(0, 0)
        self.grid_table.setObjectName("break_even_grid")
        self.grid_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.grid_table.setMinimumHeight(180)
        layout.addWidget(self.grid_table)
        self.slice_selector = QComboBox()
        layout.addWidget(QLabel(tr("break_even_slice")))
        layout.addWidget(self.slice_selector)
        self.crossings_label = QLabel(tr("break_even_no_grid"))
        self.crossings_label.setWordWrap(True)
        layout.addWidget(self.crossings_label)
        self.path_editor.changed.connect(self._controls_changed)
        for selector in (self.first_control, self.second_control):
            selector.currentIndexChanged.connect(self._inputs_changed)
        for field in (self.first_axis_input, self.second_axis_input, self.tolerance_input):
            field.textChanged.connect(self._inputs_changed)
        self.slice_selector.currentIndexChanged.connect(self._update_slice)
        self.run_button.clicked.connect(self._request)

    def set_pair(self, fixed: SavedScenario, variable: SavedScenario) -> None:
        self._fixed = fixed
        self._variable = variable
        self.pair_label.setText(tr("break_even_pair", fixed=fixed.name, variable=variable.name))
        path = rate_schedule(
            variable.snapshot.rate_plan,
            variable.snapshot.terms.term_months,
            variable.snapshot.terms.start_date,
        )
        controls = [RateControl(1, path[0].nominal_annual)]
        controls.extend(
            RateControl(row.period, row.nominal_annual)
            for row, previous in zip(path[1:], path[:-1], strict=True)
            if row.nominal_annual != previous.nominal_annual
        )
        if len(controls) == 1 and len(path) > 1:
            controls.append(RateControl(2, controls[0].nominal_annual))
        self.path_editor.set_path(first_period=1, last_period=len(path), controls=tuple(controls))
        self._controls_changed()
        if len(controls) >= 2:
            first = controls[0].nominal_annual
            second = controls[1].nominal_annual
            self.first_axis_input.setText(str(first))
            self.second_axis_input.setText(str(second))
        else:
            self.error_label.setText(tr("break_even_two_months"))
            self.run_button.setEnabled(False)

    def clear_pair(self) -> None:
        """Invalidate a bound pair when saved history may have changed."""
        self._fixed = None
        self._variable = None
        self.pair_label.setText(tr("break_even_pair_outdated"))
        self.slice_selector.clear()
        self._inputs_changed()

    def pause_for_history_refresh(self) -> BreakEvenGrid | None:
        """Hide a possibly stale result while preserving the entered path and axes."""
        if self._grid is not None:
            self._paused_grid = self._grid
        self._grid = None
        self.grid_table.setRowCount(0)
        self.grid_table.setColumnCount(0)
        self.crossings_label.setText(tr("break_even_no_grid"))
        self.run_button.setEnabled(False)
        return self._paused_grid

    def resume_after_history_refresh(self) -> None:
        """Re-enable a still-current pair without replacing the user's controls."""
        try:
            self._options()
        except (ValueError, InvalidOperation):
            self.run_button.setEnabled(False)
        else:
            self.run_button.setEnabled(self._fixed is not None and self._variable is not None)

    def _controls_changed(self) -> None:
        controls = self.path_editor.controls()
        first_index = self.first_control.currentIndex()
        second_index = self.second_control.currentIndex()
        for selector, previous in (
            (self.first_control, first_index),
            (self.second_control, second_index),
        ):
            selector.blockSignals(True)
            selector.clear()
            for index, control in enumerate(controls):
                selector.addItem(tr("break_even_month", month=control.period), index)
            selector.setCurrentIndex(min(previous, selector.count() - 1) if previous >= 0 else 0)
            selector.blockSignals(False)
        if self.second_control.count() > 1 and self.second_control.currentIndex() == 0:
            self.second_control.setCurrentIndex(1)
        self._inputs_changed()

    @staticmethod
    def _axis(text: str) -> tuple[Decimal, ...]:
        parts = [part.strip().replace(",", ".") for part in text.split(";")]
        if any(not part for part in parts):
            raise ValueError("axis contains an empty value")
        values = tuple(Decimal(part) for part in parts)
        if any(value < 0 or not value.is_finite() for value in values):
            raise ValueError("axis rates must be finite and nonnegative")
        if any(left >= right for left, right in zip(values, values[1:], strict=False)):
            raise ValueError("axis values must strictly increase")
        return values

    def _options(self) -> BreakEvenRequest:
        if self.first_control.currentIndex() == self.second_control.currentIndex():
            raise ValueError("choose two different control months")
        first_values = self._axis(self.first_axis_input.text())
        second_values = self._axis(self.second_axis_input.text())
        if len(first_values) * len(second_values) > 225:
            raise ValueError("grid exceeds 225 cells")
        tolerance = None
        if self.tolerance_input.text().strip():
            tolerance = require_money(
                Decimal(self.tolerance_input.text().strip().replace(",", ".")),
                "near tolerance",
            )
        return BreakEvenRequest(
            self.path_editor.controls(),
            self.first_control.currentIndex(),
            self.second_control.currentIndex(),
            first_values,
            second_values,
            tolerance,
        )

    def _inputs_changed(self, *_args: object) -> None:
        self._grid = None
        self._paused_grid = None
        self.grid_table.setRowCount(0)
        self.grid_table.setColumnCount(0)
        self.crossings_label.setText(tr("break_even_no_grid"))
        self.inputs_changed.emit()
        try:
            options = self._options()
        except (ValueError, InvalidOperation):
            self.cell_count.setText(tr("break_even_count_unavailable"))
            self.run_button.setEnabled(False)
            return
        count = len(options.first_values) * len(options.second_values)
        self.cell_count.setText(tr("break_even_count", count=count))
        self.run_button.setEnabled(self._fixed is not None and self._variable is not None)
        self.error_label.clear()

    def _request(self) -> None:
        try:
            options = self._options()
        except (ValueError, InvalidOperation) as error:
            self.error_label.setText(tr("break_even_input_error", detail=error))
            return
        self.error_label.clear()
        self.run_requested.emit(options)

    def set_grid(self, grid: BreakEvenGrid) -> None:
        self._grid = grid
        self._paused_grid = None
        self.run_button.setEnabled(True)
        self.error_label.clear()
        self.grid_table.setRowCount(len(grid.first_values))
        self.grid_table.setColumnCount(len(grid.second_values))
        self.grid_table.setVerticalHeaderLabels(tuple(str(value) for value in grid.first_values))
        self.grid_table.setHorizontalHeaderLabels(tuple(str(value) for value in grid.second_values))
        for row, cells in enumerate(grid.cells):
            for column, cell in enumerate(cells):
                if cell.difference is None:
                    label = tr("break_even_unavailable")
                    color = QColor("#DDDDDD")
                else:
                    label = tr(f"break_even_{cell.advantage}", difference=f"{cell.difference:+.2f}")
                    if cell.near_equal:
                        label += " " + tr("break_even_near")
                    color = QColor(
                        "#DCEBDD"
                        if cell.advantage == "fixed"
                        else "#DCE8F5"
                        if cell.advantage == "variable"
                        else "#FFF1C7"
                    )
                item = QTableWidgetItem(label)
                item.setBackground(color)
                if cell.reason is not None:
                    item.setToolTip(cell.reason)
                self.grid_table.setItem(row, column, item)
        self.slice_selector.blockSignals(True)
        self.slice_selector.clear()
        for index, value in enumerate(grid.first_values):
            self.slice_selector.addItem(tr("break_even_slice_row", value=value), index)
        self.slice_selector.blockSignals(False)
        self._update_slice()

    def _update_slice(self, *_args: object) -> None:
        grid = self._grid
        row = self.slice_selector.currentIndex()
        if grid is None or row < 0:
            return
        differences = tuple(cell.difference for cell in grid.cells[row])
        crossings = slice_crossings(grid.second_values, differences)
        if not crossings:
            self.crossings_label.setText(tr("break_even_no_crossing"))
            return
        intervals = "; ".join(f"[{first}, {last}]" for first, last in crossings)
        self.crossings_label.setText(tr("break_even_crossings", intervals=intervals))

    def show_error(self, message: str) -> None:
        self.error_label.setText(tr("break_even_run_error", detail=message))
        self.run_button.setEnabled(True)
