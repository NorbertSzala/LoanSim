"""Qt comparison plot and exact numeric values from the same projected points."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen, QPolygonF
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from loansim.analysis.comparison import ScenarioProjection
from loansim.gui.strings import percent_text, tr, tr_list

Metric = Literal[
    "balance",
    "mandatory_payment",
    "actual_cash_outflow",
    "cumulative_interest",
    "cumulative_financing_cost",
    "nominal_annual",
    "remaining_months",
]
Axis = Literal["period", "date"]
METRICS = (
    "balance",
    "mandatory_payment",
    "actual_cash_outflow",
    "cumulative_interest",
    "cumulative_financing_cost",
    "nominal_annual",
    "remaining_months",
)
BasePattern = Literal["solid", "dash", "dot", "dash_dot"]
LinePattern = BasePattern | tuple[float, ...]
PATTERNS: tuple[BasePattern, ...] = (
    "solid",
    "dash",
    "dot",
    "dash_dot",
)


def series_pattern(index: int) -> LinePattern:
    """Assign a distinct dash sequence to every member beyond the base styles."""
    if index < len(PATTERNS):
        return PATTERNS[index]
    bits = f"{index + 1:b}"
    return (8.0, 2.0, *(length for bit in bits for length in (6.0 if bit == "1" else 2.0, 2.0)))


def series_pen(color: str, pattern: LinePattern) -> QPen:
    pen = QPen(QColor(color), 2)
    if isinstance(pattern, tuple):
        pen.setDashPattern(list(pattern))
    else:
        pen.setStyle(
            {
                "solid": Qt.PenStyle.SolidLine,
                "dash": Qt.PenStyle.DashLine,
                "dot": Qt.PenStyle.DotLine,
                "dash_dot": Qt.PenStyle.DashDotLine,
            }[pattern]
        )
    return pen


def _metric_text(metric: Metric, value: Decimal | int) -> str:
    if metric == "nominal_annual":
        return percent_text(Decimal(value))
    if metric == "remaining_months":
        return str(value)
    return f"{value:.2f}"


@dataclass(frozen=True, slots=True)
class RenderSeries:
    scenario_id: str
    name: str
    color: str
    pattern: LinePattern
    x: tuple[int, ...]
    y: tuple[Decimal, ...]


class _ComparisonCanvas(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.series: tuple[RenderSeries, ...] = ()
        self.selected_metric: Metric = "balance"
        self.setMinimumHeight(210)
        self.setAccessibleName(tr("comparison_chart_name"))

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("white"))
        points = [(x, y) for series in self.series for x, y in zip(series.x, series.y, strict=True)]
        if not points:
            painter.end()
            return
        x_min = min(x for x, _ in points)
        x_max = max(x for x, _ in points)
        y_min = min(Decimal("0"), *(y for _, y in points))
        y_max = max(Decimal("0"), *(y for _, y in points))
        y_min_text = _metric_text(self.selected_metric, y_min)
        y_max_text = _metric_text(self.selected_metric, y_max)
        left = float(max(58, painter.fontMetrics().horizontalAdvance(y_max_text) + 12))
        left = max(left, float(painter.fontMetrics().horizontalAdvance(y_min_text) + 12))
        right, top, bottom = 14.0, 12.0, 32.0
        width = max(1.0, self.width() - left - right)
        height = max(1.0, self.height() - top - bottom)
        x_span = max(1, x_max - x_min)
        y_span = float(y_max - y_min) or 1.0
        painter.setPen(QPen(QColor("#555555"), 1))
        painter.drawLine(int(left), int(top), int(left), int(top + height))
        painter.drawLine(int(left), int(top + height), int(left + width), int(top + height))
        for series in self.series:
            coordinates = [
                QPointF(
                    left + width * (x - x_min) / x_span,
                    top + height * (1 - (float(y - y_min) / y_span)),
                )
                for x, y in zip(series.x, series.y, strict=True)
            ]
            path = QPolygonF(coordinates)
            painter.setPen(series_pen(series.color, series.pattern))
            if len(coordinates) == 1:
                painter.drawEllipse(coordinates[0], 2, 2)
            elif len(coordinates) > 1:
                painter.drawPolyline(path)
        painter.setPen(QColor("#333333"))
        painter.drawText(2, int(top + 10), y_max_text)
        painter.drawText(8, int(top + height), y_min_text)
        painter.end()


class ComparisonChart(QWidget):
    """Show selected result series with a period/date and PLN numeric alternative."""

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        self.metric_label = QLabel("")
        layout.addWidget(self.metric_label)
        self.canvas = _ComparisonCanvas()
        layout.addWidget(self.canvas)
        self.axis_range = QLabel("")
        layout.addWidget(self.axis_range)
        self.table = QTableWidget(0, 5)
        self.table.setObjectName("comparison_values")
        self.table.setHorizontalHeaderLabels(tr_list("comparison_table_headers"))
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAccessibleName(tr("comparison_table_name"))
        self.table.setMaximumHeight(180)
        layout.addWidget(self.table)

    def set_series(
        self,
        scenarios: tuple[ScenarioProjection, ...],
        *,
        metric: Metric,
        axis: Axis,
        pattern_indices: dict[str, int] | None = None,
    ) -> None:
        if metric not in METRICS or axis not in ("period", "date"):
            raise ValueError("unsupported comparison metric or axis")
        self.metric_label.setText(tr(f"comparison_metric_{metric}"))
        rendered: list[RenderSeries] = []
        table_rows: list[tuple[str, str, str, str, str]] = []
        for series_index, scenario in enumerate(scenarios):
            x_values: list[int] = []
            y_values: list[Decimal] = []
            for point in scenario.points:
                value = getattr(point, metric)
                if value is None:
                    displayed = (
                        tr("comparison_rate_before_first")
                        if metric == "nominal_annual" and point.period == 0
                        else tr("empty")
                    )
                else:
                    displayed = _metric_text(metric, value)
                table_rows.append(
                    (
                        scenario.name,
                        str(point.period),
                        point.date.isoformat(),
                        displayed,
                        (
                            tr(f"rate_source_{point.rate_source_kind}")
                            if point.rate_source_kind is not None
                            else tr("empty")
                        ),
                    )
                )
                if value is not None:
                    x_values.append(point.period if axis == "period" else point.date.toordinal())
                    y_values.append(Decimal(value))
            rendered.append(
                RenderSeries(
                    scenario.scenario_id,
                    scenario.name,
                    scenario.color,
                    series_pattern((pattern_indices or {}).get(scenario.scenario_id, series_index)),
                    tuple(x_values),
                    tuple(y_values),
                )
            )
        x_points = [x for series in rendered for x in series.x]
        if x_points:
            start, end = min(x_points), max(x_points)
            start_text = str(start) if axis == "period" else date.fromordinal(start).isoformat()
            end_text = str(end) if axis == "period" else date.fromordinal(end).isoformat()
            self.axis_range.setText(
                tr(
                    "comparison_axis_range",
                    axis=tr(f"comparison_axis_{axis}"),
                    start=start_text,
                    end=end_text,
                )
            )
        else:
            self.axis_range.setText(tr("comparison_axis_no_data"))
        self.canvas.selected_metric = metric
        self.canvas.series = tuple(rendered)
        self.canvas.update()
        self.table.setRowCount(len(table_rows))
        for row_index, row in enumerate(table_rows):
            for column, value in enumerate(row):
                item = QTableWidgetItem(value)
                if column in (1, 3):
                    item.setTextAlignment(
                        Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    )
                self.table.setItem(row_index, column, item)
