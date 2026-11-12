"""Synchronized comparison dashboard for saved result projections."""

from dataclasses import dataclass
from decimal import Decimal
from typing import cast

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from loansim.analysis.comparison import (
    ScenarioProjection,
    analysis_precision,
    assumption_differences,
    cost_mismatch_reasons,
    financing_cost_difference,
)
from loansim.core.models import (
    Charge,
    ChargeCategory,
    InstallmentType,
    OverpaymentPlan,
)
from loansim.core.rates import FixedRate, PeriodicallyFixedRate, RatePlan, VariableRate
from loansim.data.repository import SavedScenario
from loansim.gui.comparison_chart import (
    METRICS,
    Axis,
    ComparisonChart,
    Metric,
    series_pattern,
    series_pen,
)
from loansim.gui.strings import percent_text, tr, tr_list


@dataclass(frozen=True, slots=True)
class WaterfallStep:
    label: str
    start: Decimal
    end: Decimal


def _rate_assumption(plan: RatePlan) -> str:
    if isinstance(plan, FixedRate):
        return tr(
            "comparison_fixed_rate", rate=percent_text(plan.nominal_annual), source=plan.source_name
        )
    if isinstance(plan, PeriodicallyFixedRate):
        return tr(
            "comparison_periodic_rate",
            rate=percent_text(plan.initial_nominal_annual),
            months=plan.fixed_months,
            follow_on=_rate_assumption(plan.follow_on),
        )
    observations = ", ".join(
        tr(
            "comparison_rate_observation",
            period=item.period,
            rate=percent_text(item.index_annual),
            kind=tr(f"observation_{item.kind}"),
            source=item.source_name,
            dates=(
                tr(
                    "comparison_rate_observation_dates",
                    observed=item.observed_on,
                    published=item.published_on,
                )
                if item.kind == "historical"
                else ""
            ),
        )
        for item in plan.observations
    )
    return tr(
        "comparison_variable_rate",
        index=plan.index_name,
        margin=percent_text(plan.margin),
        as_of=plan.as_of_date,
        observations=observations,
    )


def _overpayment_assumption(plan: OverpaymentPlan) -> str:
    one_time = ", ".join(
        tr("comparison_one_time_extra", period=item.period, amount=f"{item.amount:.2f}")
        for item in plan.one_time
    ) or tr("comparison_none")
    cap = f"{plan.monthly_cap:.2f} PLN" if plan.monthly_cap is not None else tr("comparison_none")
    return tr(
        "comparison_overpayment_plan",
        response=tr(
            "response_shorten" if plan.response.value == "shorten_term" else "response_lower"
        ),
        regular=f"{plan.regular_amount:.2f}",
        one_time=one_time,
        cap=cap,
    )


def _charge_assumption(charge: Charge) -> str:
    category = {
        ChargeCategory.MANDATORY_CREDIT: "charge_mandatory",
        ChargeCategory.OPTIONAL_CREDIT: "charge_optional",
        ChargeCategory.ACQUISITION: "charge_acquisition",
    }[charge.category]
    return tr(
        "comparison_charge",
        name=charge.name or tr("default_charge_name"),
        amount=f"{charge.amount:.2f}",
        category=tr(category),
        cadence=tr(f"cadence_{charge.cadence.value}"),
        funding=tr("funding_financed" if charge.funding.value == "financed" else "funding_own"),
        payee=tr(f"payee_{charge.payee.value}"),
        due=charge.due_period,
        last=(
            tr("comparison_charge_until", period=charge.last_period)
            if charge.last_period is not None
            else ""
        ),
    )


def _assumption_text(field: str, value: object) -> str:
    if field == "rate_plan" and isinstance(value, (FixedRate, VariableRate, PeriodicallyFixedRate)):
        return _rate_assumption(value)
    if field == "overpayments" and isinstance(value, OverpaymentPlan):
        return _overpayment_assumption(value)
    if field == "charges" and isinstance(value, tuple):
        return "; ".join(_charge_assumption(item) for item in value) or tr("comparison_none")
    if field in ("purchase_loan", "property_price", "down_payment"):
        return f"{value:.2f} PLN" if isinstance(value, Decimal) else tr("comparison_no_property")
    if field == "term_months":
        return tr("comparison_months", value=value)
    if field == "installment_type" and isinstance(value, InstallmentType):
        return tr(f"installment_{value.value}")
    return str(value)


class _WaterfallCanvas(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.steps: tuple[WaterfallStep, ...] = ()
        self.setMinimumHeight(150)
        self.setAccessibleName(tr("waterfall_chart_name"))

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("white"))
        if not self.steps:
            painter.end()
            return
        left = 165
        usable = max(1, self.width() - left - 15)
        maximum = max((step.end for step in self.steps), default=Decimal("0"))
        scale = float(maximum) if maximum > 0 else 1.0
        height = max(20, (self.height() - 12) // len(self.steps))
        for index, step in enumerate(self.steps):
            y = 8 + index * height
            x0 = left + int(usable * float(step.start) / scale)
            x1 = left + int(usable * float(step.end) / scale)
            painter.fillRect(x0, y, max(1, x1 - x0), max(8, height - 8), QColor("#3355AA"))
            painter.setPen(QColor("#222222"))
            painter.drawText(4, y + 15, step.label)
        painter.end()


class CostWaterfall(QWidget):
    """Financing cost steps with principal and acquisition amounts disclosed apart."""

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        self.heading = QLabel(tr("waterfall_heading_empty"))
        layout.addWidget(self.heading)
        self.canvas = _WaterfallCanvas()
        layout.addWidget(self.canvas)
        self.table = QTableWidget(0, 2)
        self.table.setObjectName("cost_waterfall_values")
        self.table.setHorizontalHeaderLabels(tr_list("waterfall_table_headers"))
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setMaximumHeight(120)
        layout.addWidget(self.table)
        self.total = QLabel(tr("empty"))
        self.principal = QLabel(tr("empty"))
        self.initial_debt = QLabel(tr("empty"))
        self.acquisition = QLabel(tr("empty"))
        layout.addWidget(self.total)
        layout.addWidget(self.principal)
        layout.addWidget(self.initial_debt)
        layout.addWidget(self.acquisition)
        layout.addWidget(QLabel(tr("waterfall_note")))

    @analysis_precision
    def set_scenario(
        self, record: SavedScenario | None, projection: ScenarioProjection | None
    ) -> None:
        if record is None or projection is None:
            self.heading.setText(tr("waterfall_heading_empty"))
            self.canvas.steps = ()
            self.canvas.update()
            self.table.setRowCount(0)
            for value_label in (self.total, self.principal, self.initial_debt, self.acquisition):
                value_label.setText(tr("empty"))
            return
        self.heading.setText(tr("waterfall_heading", name=record.name))
        costs = projection.costs
        values = (
            (tr("waterfall_interest"), costs.interest),
            (tr("waterfall_mandatory"), costs.mandatory_charges),
            (tr("waterfall_optional"), costs.optional_charges),
        )
        running = Decimal("0.00")
        steps = []
        for cost_label, amount in values:
            steps.append(WaterfallStep(cost_label, running, running + amount))
            running += amount
        self.canvas.steps = tuple(steps)
        self.canvas.update()
        self.table.setRowCount(len(values))
        for row, (cost_label, amount) in enumerate(values):
            self.table.setItem(row, 0, QTableWidgetItem(cost_label))
            self.table.setItem(row, 1, QTableWidgetItem(f"{amount:.2f}"))
        self.total.setText(tr("waterfall_total", value=f"{costs.financing_cost:.2f}"))
        self.principal.setText(
            tr("waterfall_principal", value=f"{record.snapshot.terms.purchase_loan:.2f}")
        )
        self.initial_debt.setText(
            tr("waterfall_initial_debt", value=f"{record.snapshot.result.initial_debt:.2f}")
        )
        self.acquisition.setText(
            tr("waterfall_acquisition", value=f"{costs.acquisition_charges:.2f}")
        )


class ComparisonView(QWidget):
    """Present selected snapshots without recalculation or ranking."""

    save_set_requested = Signal(str, tuple)

    def __init__(
        self, *, initial_metric: Metric = "balance", initial_axis: Axis = "period"
    ) -> None:
        super().__init__()
        if initial_metric not in METRICS or initial_axis not in ("period", "date"):
            raise ValueError("unsupported comparison metric or axis")
        self._projections: tuple[ScenarioProjection, ...] = ()
        self._records: dict[str, SavedScenario] = {}
        self._row_ids: tuple[str, ...] = ()
        self._pattern_indices: dict[str, int] = {}
        self._missing_visible_ids: set[str] = set()
        outer = QVBoxLayout(self)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        self.scroll_area.setWidget(content)
        outer.addWidget(self.scroll_area)
        self.notice = QLabel(tr("estimate_notice"))
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        self.differences = QLabel(tr("comparison_no_differences"))
        self.differences.setWordWrap(True)
        layout.addWidget(self.differences)
        self.assumptions = QTableWidget(0, 0)
        self.assumptions.setObjectName("comparison_assumptions")
        self.assumptions.setAccessibleName(tr("comparison_assumptions_name"))
        self.assumptions.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.assumptions.setWordWrap(True)
        self.assumptions.setMaximumHeight(150)
        layout.addWidget(self.assumptions)
        self.rate_paths = QLabel("")
        self.rate_paths.setWordWrap(True)
        layout.addWidget(self.rate_paths)
        set_controls = QHBoxLayout()
        self.set_name = QLineEdit()
        self.set_name.setPlaceholderText(tr("comparison_set_name"))
        self.save_set_button = QPushButton(tr("comparison_save_set"))
        self.save_set_button.setEnabled(False)
        set_controls.addWidget(self.set_name)
        set_controls.addWidget(self.save_set_button)
        layout.addLayout(set_controls)
        self.visible = QListWidget()
        self.visible.setObjectName("comparison_visibility")
        self.visible.setAccessibleName(tr("comparison_visibility_name"))
        self.visible.setIconSize(QSize(64, 12))
        self.visible.setMaximumHeight(120)
        layout.addWidget(self.visible)
        controls = QFormLayout()
        self.metric_selector = QComboBox()
        self.metric_selector.setObjectName("comparison_metric")
        for name in METRICS:
            self.metric_selector.addItem(tr(f"comparison_metric_{name}"), name)
        self.metric_selector.setCurrentIndex(self.metric_selector.findData(initial_metric))
        controls.addRow(tr("comparison_metric_label"), self.metric_selector)
        self.axis = QComboBox()
        self.axis.setObjectName("comparison_axis")
        for name in ("period", "date"):
            self.axis.addItem(tr(f"comparison_axis_{name}"), name)
        self.axis.setCurrentIndex(self.axis.findData(initial_axis))
        controls.addRow(tr("comparison_axis_label"), self.axis)
        layout.addLayout(controls)
        self.summary = QTableWidget(0, 7)
        self.summary.setObjectName("comparison_summary")
        self.summary.setHorizontalHeaderLabels(tr_list("comparison_summary_headers"))
        self.summary.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.summary.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.summary.setMaximumHeight(150)
        layout.addWidget(self.summary)
        self.chart = ComparisonChart()
        layout.addWidget(self.chart)
        self.waterfall = CostWaterfall()
        layout.addWidget(self.waterfall)
        self.visible.itemChanged.connect(self._refresh)
        self.metric_selector.currentIndexChanged.connect(self._refresh)
        self.axis.currentIndexChanged.connect(self._refresh)
        self.set_name.textChanged.connect(self._update_set_button)
        self.save_set_button.clicked.connect(self._request_save_set)

    def _update_set_button(self) -> None:
        self.save_set_button.setEnabled(
            bool(self.set_name.text().strip())
            and len(self._row_ids) >= 2
            and {item.scenario_id for item in self._projections} == set(self._row_ids)
        )

    def _request_save_set(self) -> None:
        if self.save_set_button.isEnabled():
            self.save_set_requested.emit(self.set_name.text().strip(), self._row_ids)

    def current_view_state(self) -> tuple[Metric, Axis, tuple[str, ...]]:
        """Capture the plot controls, including saved members no longer available."""
        checked = self._missing_visible_ids | {
            self.visible.item(row).data(Qt.ItemDataRole.UserRole)
            for row in range(self.visible.count())
            if self.visible.item(row).checkState() is Qt.CheckState.Checked
        }
        return (
            cast(Metric, self.metric_selector.currentData()),
            cast(Axis, self.axis.currentData()),
            tuple(identifier for identifier in self._row_ids if identifier in checked),
        )

    def set_comparison(
        self,
        records: tuple[SavedScenario, ...],
        projections: tuple[ScenarioProjection, ...],
        *,
        selected_ids: tuple[str, ...] | None = None,
        metric: Metric | None = None,
        axis: Axis | None = None,
        visible_ids: tuple[str, ...] | None = None,
    ) -> None:
        if tuple(record.id for record in records) != tuple(
            projection.scenario_id for projection in projections
        ):
            raise ValueError("scenario records and projections do not match")
        selected_ids = (
            selected_ids if selected_ids is not None else tuple(record.id for record in records)
        )
        if len(set(selected_ids)) != len(selected_ids) or any(
            record.id not in selected_ids for record in records
        ):
            raise ValueError("comparison selection is invalid")
        if metric is not None and metric not in METRICS:
            raise ValueError("comparison metric is invalid")
        if axis is not None and axis not in ("period", "date"):
            raise ValueError("comparison axis is invalid")
        visible_ids = selected_ids if visible_ids is None else visible_ids
        if len(set(visible_ids)) != len(visible_ids) or not set(visible_ids) <= set(selected_ids):
            raise ValueError("comparison visible members are invalid")
        if selected_ids != self._row_ids:
            self.set_name.clear()
            metric = "balance" if metric is None else metric
            axis = "period" if axis is None else axis
        self._projections = projections
        self._records = {record.id: record for record in records}
        self._row_ids = selected_ids
        self._pattern_indices = {identifier: index for index, identifier in enumerate(selected_ids)}
        self._missing_visible_ids = set(visible_ids) - set(self._records)
        if metric is not None:
            self.metric_selector.blockSignals(True)
            self.metric_selector.setCurrentIndex(self.metric_selector.findData(metric))
            self.metric_selector.blockSignals(False)
        if axis is not None:
            self.axis.blockSignals(True)
            self.axis.setCurrentIndex(self.axis.findData(axis))
            self.axis.blockSignals(False)
        by_id = {record.id: record for record in records}
        differences = assumption_differences(records)
        warning = (
            tr(
                "comparison_differences",
                names=", ".join(tr(f"comparison_field_{name}") for name in differences),
            )
            if differences
            else tr("comparison_no_differences")
        )
        if len(records) != len(selected_ids):
            warning += " " + tr("comparison_missing_warning")
        self.differences.setText(warning)
        self.assumptions.setRowCount(len(differences))
        self.assumptions.setColumnCount(len(records) + 1)
        header = self.assumptions.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        for column in range(1, len(records) + 1):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        self.assumptions.setHorizontalHeaderLabels(
            [tr("comparison_assumption_header"), *(record.name for record in records)]
        )
        for row, field in enumerate(differences):
            self.assumptions.setItem(row, 0, QTableWidgetItem(tr(f"comparison_field_{field}")))
            for column, record in enumerate(records, start=1):
                if hasattr(record.snapshot.terms, field):
                    value = getattr(record.snapshot.terms, field)
                elif field == "convention_id":
                    value = record.snapshot.result.convention_id
                elif field == "engine_version":
                    value = record.engine_version
                else:
                    value = getattr(record.snapshot, field)
                display = _assumption_text(field, value)
                assumption_item = QTableWidgetItem(display)
                assumption_item.setToolTip(display)
                self.assumptions.setItem(row, column, assumption_item)
        self.assumptions.resizeRowsToContents()
        path_lines = []
        for projection in projections:
            sources = dict.fromkeys(
                (point.rate_source_kind, point.rate_source_name)
                for point in projection.points
                if point.rate_source_kind is not None
            )
            labels = ", ".join(
                f"{tr(f'rate_source_{kind}')} ({source})" for kind, source in sources
            )
            path_lines.append(f"{projection.name}: {labels}")
        self.rate_paths.setText(tr("comparison_rate_paths", paths="; ".join(path_lines)))
        self.visible.blockSignals(True)
        self.visible.clear()
        for record, projection in zip(records, projections, strict=True):
            series_index = self._pattern_indices[record.id]
            pattern = series_pattern(series_index)
            pattern_name = (
                tr("comparison_pattern_custom", number=series_index + 1)
                if isinstance(pattern, tuple)
                else tr(f"comparison_pattern_{pattern}")
            )
            item = QListWidgetItem(f"{projection.name} — {pattern_name}")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if record.id in visible_ids else Qt.CheckState.Unchecked
            )
            item.setData(Qt.ItemDataRole.UserRole, record.id)
            swatch = QPixmap(64, 12)
            swatch.fill(QColor("white"))
            painter = QPainter(swatch)
            painter.setPen(series_pen(projection.color, pattern))
            painter.drawLine(2, 6, 62, 6)
            painter.end()
            item.setIcon(QIcon(swatch))
            self.visible.addItem(item)
        self.summary.setRowCount(len(selected_ids))
        reference = by_id.get(selected_ids[0]) if selected_ids else None
        for row, identifier in enumerate(selected_ids):
            selected_record = by_id.get(identifier)
            if selected_record is None:
                values = (identifier,) + (tr("comparison_missing_value"),) * 6
                for column, value in enumerate(values):
                    self.summary.setItem(row, column, QTableWidgetItem(value))
                continue
            result = selected_record.snapshot.result
            if reference is None:
                delta_text = tr("comparison_missing_reference")
            else:
                delta = financing_cost_difference(reference, selected_record)
                if delta is None:
                    reasons = cost_mismatch_reasons(reference, selected_record)
                    delta_text = tr(
                        "comparison_unavailable_delta",
                        reasons=", ".join(tr(f"comparison_field_{name}") for name in reasons),
                    )
                else:
                    delta_text = f"{delta:+.2f}"
            values = (
                selected_record.name,
                f"{result.total_interest:.2f}",
                f"{result.total_financing_charges:.2f}",
                f"{result.financing_cost:.2f}",
                str(result.effective_months),
                selected_record.engine_version,
                delta_text,
            )
            for column, value in enumerate(values):
                self.summary.setItem(row, column, QTableWidgetItem(value))
        self.visible.blockSignals(False)
        self._update_set_button()
        self._refresh()

    def _refresh(self, *_args: object) -> None:
        shown_ids = {
            self.visible.item(row).data(Qt.ItemDataRole.UserRole)
            for row in range(self.visible.count())
            if self.visible.item(row).checkState() is Qt.CheckState.Checked
        }
        visible = tuple(
            projection for projection in self._projections if projection.scenario_id in shown_ids
        )
        self.chart.set_series(
            visible,
            metric=cast(Metric, self.metric_selector.currentData()),
            axis=cast(Axis, self.axis.currentData()),
            pattern_indices=self._pattern_indices,
        )
        first = visible[0] if visible else None
        self.waterfall.set_scenario(self._records.get(first.scenario_id) if first else None, first)
