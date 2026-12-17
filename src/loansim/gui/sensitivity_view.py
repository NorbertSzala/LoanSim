"""Interactive numeric heatmap for explicitly hypothetical sensitivity grids."""

from decimal import Decimal, InvalidOperation
from importlib.metadata import version
from typing import Literal, cast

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

from loansim.analysis.sensitivity import SensitivityGrid
from loansim.core.models import require_decimal, require_money
from loansim.data.repository import SavedScenario
from loansim.gui.strings import localize_core_error, tr

SensitivityMetric = Literal["interest", "financing_cost", "months"]


def _rate_label(rate: Decimal) -> str:
    if -6 <= rate.adjusted() <= 6:
        return f"{rate * 100:.2f}%"
    mantissa, exponent = format(rate, ".6E").split("E")
    return f"{mantissa}E{int(exponent) + 2:+d}%"


class SensitivityView(QScrollArea):
    """Collect explicit axes and display every modeled or infeasible cell."""

    run_requested = Signal(tuple, tuple)
    inputs_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._grid: SensitivityGrid | None = None
        content = QWidget()
        layout = QVBoxLayout(content)
        self.scenario_label = QLabel(tr("sensitivity_choose_scenario"))
        self.scenario_label.setWordWrap(True)
        layout.addWidget(self.scenario_label)
        assumption = QLabel(tr("sensitivity_assumption"))
        assumption.setWordWrap(True)
        layout.addWidget(assumption)
        fields = QFormLayout()
        self.rates_input = QLineEdit()
        self.rates_input.setObjectName("sensitivity_rates")
        self.rates_input.setPlaceholderText("0.05; 0.07; 0.09")
        fields.addRow(tr("sensitivity_rates_label"), self.rates_input)
        self.extras_input = QLineEdit()
        self.extras_input.setObjectName("sensitivity_extras")
        self.extras_input.setPlaceholderText("0; 500; 1000")
        fields.addRow(tr("sensitivity_extras_label"), self.extras_input)
        self.metric_selector = QComboBox()
        self.metric_selector.setObjectName("sensitivity_metric")
        for key in ("interest", "financing_cost", "months"):
            self.metric_selector.addItem(tr(f"sensitivity_metric_{key}"), key)
        fields.addRow(tr("sensitivity_metric_label"), self.metric_selector)
        layout.addLayout(fields)
        self.run_button = QPushButton(tr("sensitivity_run"))
        self.run_button.setEnabled(False)
        layout.addWidget(self.run_button)
        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)
        self.heatmap = QTableWidget(0, 0)
        self.heatmap.setObjectName("sensitivity_heatmap")
        self.heatmap.setAccessibleName(tr("sensitivity_heatmap_name"))
        self.heatmap.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.heatmap)
        self.details = QLabel("")
        self.details.setWordWrap(True)
        layout.addWidget(self.details)
        self.setWidgetResizable(True)
        self.setWidget(content)
        self.run_button.clicked.connect(self._request)
        self.rates_input.textChanged.connect(self._inputs_changed)
        self.extras_input.textChanged.connect(self._inputs_changed)
        self.metric_selector.currentIndexChanged.connect(self._render)
        self.heatmap.cellClicked.connect(self._show_details)

    def _inputs_changed(self) -> None:
        self._grid = None
        self.error_label.clear()
        self._render()
        self.inputs_changed.emit()

    def set_scenario(self, record: SavedScenario) -> None:
        self.scenario_label.setText(
            tr(
                "sensitivity_scenario",
                name=record.name,
                version=record.engine_version,
                current=version("loansim"),
            )
        )
        self.run_button.setEnabled(True)
        self.error_label.clear()
        self._grid = None
        self._render()

    def mark_unavailable(self, reason: str) -> None:
        self.scenario_label.setText(reason)
        self.run_button.setEnabled(False)
        self.error_label.clear()
        self._grid = None
        self._render()

    @staticmethod
    def _numbers(text: str) -> tuple[Decimal, ...]:
        parts = [part.strip().replace(",", ".") for part in text.split(";")]
        if not parts or any(not part for part in parts):
            raise ValueError("enter semicolon-separated values")
        return tuple(Decimal(part) for part in parts)

    def _request(self) -> None:
        try:
            rates = self._numbers(self.rates_input.text())
            extras = self._numbers(self.extras_input.text())
            for rate in rates:
                require_decimal(rate, "annual_rate")
                if rate < 0:
                    raise ValueError("annual rate must be nonnegative")
            for extra in extras:
                require_money(extra, "monthly_extra")
            if len(rates) * len(extras) > 225:
                raise ValueError("grid exceeds 225 cells")
        except (InvalidOperation, ValueError) as error:
            self.error_label.setText(tr("sensitivity_input_error", detail=error))
            return
        self.error_label.clear()
        self.run_requested.emit(rates, extras)

    def set_grid(self, grid: SensitivityGrid) -> None:
        self._grid = grid
        self.error_label.clear()
        self.details.clear()
        self._render()

    def show_error(self, message: str) -> None:
        self.error_label.setText(tr("sensitivity_run_error", detail=message))

    def _render(self, *_args: object) -> None:
        grid = self._grid
        if grid is None:
            self.heatmap.setRowCount(0)
            self.heatmap.setColumnCount(0)
            self.details.clear()
            return
        metric = cast(SensitivityMetric, self.metric_selector.currentData())
        self.heatmap.setRowCount(len(grid.rates))
        self.heatmap.setColumnCount(len(grid.monthly_extras))
        self.heatmap.setVerticalHeaderLabels([_rate_label(rate) for rate in grid.rates])
        for index, rate in enumerate(grid.rates):
            header = self.heatmap.verticalHeaderItem(index)
            if header is not None:
                header.setToolTip(tr("sensitivity_rate_exact", rate=format(rate, "E")))
        self.heatmap.setHorizontalHeaderLabels(
            [f"{extra:.2f} PLN" for extra in grid.monthly_extras]
        )
        available = [
            value
            for row in grid.cells
            for cell in row
            if (value := getattr(cell, metric)) is not None
        ]
        minimum = min(available) if available else 0
        maximum = max(available) if available else 0
        span = float(maximum - minimum) or 1.0
        for row_index, row in enumerate(grid.cells):
            for column, cell in enumerate(row):
                value = getattr(cell, metric)
                item = QTableWidgetItem(tr("sensitivity_nd") if value is None else str(value))
                if cell.reason is not None:
                    reason, _field = localize_core_error(cell.reason)
                    item.setToolTip(tr("sensitivity_cell_reason", reason=reason))
                    item.setBackground(QColor("#E6E6E6"))
                else:
                    item.setToolTip(
                        tr(
                            "sensitivity_cell_details",
                            interest=cell.interest,
                            cost=cell.financing_cost,
                            months=cell.months,
                        )
                    )
                    intensity = int(220 - 110 * float(value - minimum) / span)
                    item.setBackground(QColor(225, 238, intensity))
                self.heatmap.setItem(row_index, column, item)

    def _show_details(self, row: int, column: int) -> None:
        item = self.heatmap.item(row, column)
        self.details.setText(item.toolTip() if item is not None else "")
