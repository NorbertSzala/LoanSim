"""Graph and editable exact-month table for hypothetical stepwise rates."""

from decimal import Decimal, InvalidOperation

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from loansim.analysis.stress import RateControl, expand_rate_controls
from loansim.gui.strings import tr


class RatePathCanvas(QWidget):
    """Draw monthly step values and let a user drag exact control points."""

    controls_changed = Signal(tuple)

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(480, 180)
        self._first = 1
        self._last = 1
        self._controls: tuple[RateControl, ...] = ()
        self._drag_index: int | None = None

    def set_path(
        self, first_period: int, last_period: int, controls: tuple[RateControl, ...]
    ) -> None:
        self._first = first_period
        self._last = last_period
        self._controls = controls
        self.update()

    def month_x(self, period: int) -> int:
        width = max(self.width() - 72, 1)
        if self._last == self._first:
            return 36 + width // 2
        return 36 + round((period - self._first) * width / (self._last - self._first))

    def _max_rate(self) -> Decimal:
        highest = max((point.nominal_annual for point in self._controls), default=Decimal("0"))
        return max(highest, Decimal("0.15")) * Decimal("1.2")

    def _rate_y(self, rate: Decimal) -> int:
        height = max(self.height() - 50, 1)
        return 20 + round(float((self._max_rate() - rate) / self._max_rate()) * height)

    def point_position(self, index: int) -> QPoint:
        point = self._controls[index]
        return QPoint(self.month_x(point.period), self._rate_y(point.nominal_annual))

    def _month_at(self, x: int) -> int:
        if self._last == self._first:
            return self._first
        width = max(self.width() - 72, 1)
        return max(
            self._first,
            min(self._last, self._first + round((x - 36) * (self._last - self._first) / width)),
        )

    def _rate_at(self, y: int) -> Decimal:
        height = max(self.height() - 50, 1)
        fraction = max(0.0, min(1.0, (y - 20) / height))
        return (self._max_rate() * Decimal(str(1.0 - fraction))).quantize(Decimal("0.0001"))

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#FFFFFF"))
        painter.setPen(QPen(QColor("#666666"), 1))
        painter.drawLine(36, 20, 36, self.height() - 30)
        painter.drawLine(36, self.height() - 30, self.width() - 36, self.height() - 30)
        painter.drawText(40, 15, tr("rate_path_axis_rate"))
        painter.drawText(self.width() - 105, self.height() - 10, tr("rate_path_axis_month"))
        if not self._controls:
            painter.end()
            return
        rates = expand_rate_controls(
            self._controls, first_period=self._first, last_period=self._last
        )
        painter.setPen(QPen(QColor("#2559A5"), 2))
        for index in range(len(rates) - 1):
            first_x = self.month_x(self._first + index)
            next_x = self.month_x(self._first + index + 1)
            current_y = self._rate_y(rates[index])
            next_y = self._rate_y(rates[index + 1])
            painter.drawLine(first_x, current_y, next_x, current_y)
            if current_y != next_y:
                painter.drawLine(next_x, current_y, next_x, next_y)
        painter.setBrush(QColor("#D64444"))
        painter.setPen(QPen(QColor("#8B2222"), 1))
        for index in range(len(self._controls)):
            center = self.point_position(index)
            painter.drawEllipse(center, 5, 5)
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        closest = next(
            (
                index
                for index in range(len(self._controls))
                if (self.point_position(index) - event.position().toPoint()).manhattanLength() <= 14
            ),
            None,
        )
        self._drag_index = closest

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        index = self._drag_index
        if index is None:
            return
        current = self._controls[index]
        minimum = self._first if index == 0 else self._controls[index - 1].period + 1
        maximum = (
            self._first
            if index == 0
            else self._last
            if index + 1 == len(self._controls)
            else self._controls[index + 1].period - 1
        )
        period = max(minimum, min(maximum, self._month_at(round(event.position().x()))))
        old_y = self.point_position(index).y()
        rate = (
            current.nominal_annual
            if abs(round(event.position().y()) - old_y) <= 3
            else self._rate_at(round(event.position().y()))
        )
        if period == current.period and rate == current.nominal_annual:
            return
        controls = list(self._controls)
        controls[index] = RateControl(period, rate)
        self._controls = tuple(controls)
        self.update()
        self.controls_changed.emit(self._controls)

    def mouseReleaseEvent(self, _event: QMouseEvent) -> None:
        self._drag_index = None


class RatePathEditor(QWidget):
    """Keep chart controls and exact monthly rates synchronized."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._first = 1
        self._last = 1
        self._controls: tuple[RateControl, ...] = ()
        layout = QVBoxLayout(self)
        self.canvas = RatePathCanvas()
        layout.addWidget(self.canvas)
        tables = QHBoxLayout()
        self.control_table = QTableWidget(0, 2)
        self.control_table.setObjectName("rate_controls")
        self.control_table.setHorizontalHeaderLabels(
            (tr("rate_path_header_month"), tr("rate_path_header_rate"))
        )
        self.control_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        tables.addWidget(self.control_table)
        self.monthly_table = QTableWidget(0, 2)
        self.monthly_table.setObjectName("rate_months")
        self.monthly_table.setHorizontalHeaderLabels(
            (tr("rate_path_header_month"), tr("rate_path_header_rate"))
        )
        self.monthly_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        tables.addWidget(self.monthly_table)
        layout.addLayout(tables)
        buttons = QHBoxLayout()
        self.add_button = QPushButton(tr("rate_path_add"))
        self.remove_button = QPushButton(tr("rate_path_remove"))
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        layout.addLayout(buttons)
        self.error_label = QLabel("")
        layout.addWidget(self.error_label)
        self.canvas.controls_changed.connect(self._canvas_changed)
        self.control_table.cellChanged.connect(self._control_cell_changed)
        self.monthly_table.cellChanged.connect(self._monthly_cell_changed)
        self.add_button.clicked.connect(self._add_control)
        self.remove_button.clicked.connect(self._remove_control)

    def set_path(
        self, *, first_period: int, last_period: int, controls: tuple[RateControl, ...]
    ) -> None:
        expand_rate_controls(controls, first_period=first_period, last_period=last_period)
        self._first = first_period
        self._last = last_period
        self._controls = controls
        self.error_label.clear()
        self._render()

    def controls(self) -> tuple[RateControl, ...]:
        return self._controls

    @staticmethod
    def _cell_text(table: QTableWidget, row: int, column: int) -> str:
        item = table.item(row, column)
        if item is None:
            raise ValueError("rate path table cell is missing")
        return item.text()

    def _render(self) -> None:
        self.canvas.set_path(self._first, self._last, self._controls)
        self.control_table.blockSignals(True)
        self.monthly_table.blockSignals(True)
        try:
            self.control_table.setRowCount(len(self._controls))
            for row, control in enumerate(self._controls):
                self.control_table.setItem(row, 0, QTableWidgetItem(str(control.period)))
                self.control_table.setItem(row, 1, QTableWidgetItem(str(control.nominal_annual)))
            rates = expand_rate_controls(
                self._controls, first_period=self._first, last_period=self._last
            )
            self.monthly_table.setRowCount(len(rates))
            for row, rate in enumerate(rates):
                month = QTableWidgetItem(str(self._first + row))
                month.setFlags(month.flags() & ~Qt.ItemFlag.ItemIsEditable)
                self.monthly_table.setItem(row, 0, month)
                self.monthly_table.setItem(row, 1, QTableWidgetItem(str(rate)))
        finally:
            self.control_table.blockSignals(False)
            self.monthly_table.blockSignals(False)

    def _canvas_changed(self, controls: tuple[RateControl, ...]) -> None:
        self._controls = controls
        self.error_label.clear()
        self._render()
        self.changed.emit()

    def _control_cell_changed(self, _row: int, _column: int) -> None:
        try:
            controls = tuple(
                RateControl(
                    int(self._cell_text(self.control_table, row, 0)),
                    Decimal(self._cell_text(self.control_table, row, 1).replace(",", ".")),
                )
                for row in range(self.control_table.rowCount())
            )
            expand_rate_controls(controls, first_period=self._first, last_period=self._last)
        except (ValueError, InvalidOperation, AttributeError) as error:
            self.error_label.setText(str(error))
            self._render()
            return
        self._controls = controls
        self.error_label.clear()
        self._render()
        self.changed.emit()

    def _monthly_cell_changed(self, row: int, column: int) -> None:
        if column != 1:
            return
        try:
            entered = RateControl(
                self._first + row,
                Decimal(self._cell_text(self.monthly_table, row, 1).replace(",", ".")),
            )
        except (ValueError, InvalidOperation, AttributeError) as error:
            self.error_label.setText(str(error))
            self._render()
            return
        prior = expand_rate_controls(
            self._controls, first_period=self._first, last_period=self._last
        )
        if entered.nominal_annual == prior[row]:
            self._render()
            return
        by_month = {control.period: control.nominal_annual for control in self._controls}
        by_month[entered.period] = entered.nominal_annual
        if entered.period < self._last and entered.period + 1 not in by_month:
            by_month[entered.period + 1] = prior[row + 1]
        self._controls = tuple(RateControl(month, by_month[month]) for month in sorted(by_month))
        self.error_label.clear()
        self._render()
        self.changed.emit()

    def _add_control(self) -> None:
        rates = expand_rate_controls(
            self._controls, first_period=self._first, last_period=self._last
        )
        existing = {control.period for control in self._controls}
        month = next(
            (period for period in range(self._first + 1, self._last + 1) if period not in existing),
            None,
        )
        if month is None:
            return
        controls = (*self._controls, RateControl(month, rates[month - self._first]))
        self._controls = tuple(sorted(controls, key=lambda item: item.period))
        self._render()
        self.changed.emit()

    def _remove_control(self) -> None:
        row = self.control_table.currentRow()
        if row <= 0 or row >= len(self._controls):
            return
        self._controls = self._controls[:row] + self._controls[row + 1 :]
        self._render()
        self.changed.emit()
