"""Explicit household stress controls and an auditable monthly result table."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from loansim.analysis.risk import HouseholdInputs, RiskIndicator
from loansim.analysis.risk_sensitivity import RiskSensitivityGrid
from loansim.analysis.stress import IncomeControl, RateControl, StressAdjustments, StressOutcome
from loansim.core.models import require_money
from loansim.core.rates import FixedRate, PeriodicallyFixedRate, rate_schedule
from loansim.data.codec import ScenarioSnapshot
from loansim.gui.rate_path_editor import RatePathEditor
from loansim.gui.strings import tr, tr_list


@dataclass(frozen=True, slots=True)
class RiskGridRequest:
    household: HouseholdInputs
    adjustments: StressAdjustments
    controls: tuple[RateControl, ...]
    first_index: int
    second_index: int
    first_values: tuple[Decimal, ...]
    second_values: tuple[Decimal, ...]


class RiskStressView(QWidget):
    """Collect disclosed stress inputs and show every modeled risk month."""

    run_requested = Signal(object, object)
    sensitivity_requested = Signal(object)
    inputs_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._snapshot: ScenarioSnapshot | None = None
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        self.scenario_label = QLabel(tr("risk_choose_scenario"))
        layout.addWidget(self.scenario_label)
        self.notice = QLabel(tr("risk_assumption"))
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        fields = QFormLayout()
        self.income_input = QLineEdit()
        self.expenses_input = QLineEdit()
        self.reserves_input = QLineEdit()
        self.budget_input = QLineEdit()
        self.income_path_input = QLineEdit()
        self.charge_replacements_input = QLineEdit()
        self.reserve_reduction_input = QLineEdit()
        for key, widget in (
            ("risk_income", self.income_input),
            ("risk_expenses", self.expenses_input),
            ("risk_reserves", self.reserves_input),
            ("risk_budget", self.budget_input),
            ("risk_income_path", self.income_path_input),
            ("risk_charge_replacements", self.charge_replacements_input),
            ("risk_reserve_reduction", self.reserve_reduction_input),
        ):
            widget.setObjectName(key)
            fields.addRow(tr(key), widget)
            widget.textChanged.connect(self._inputs_changed)
        self.income_path_input.setPlaceholderText("1:2000; 7:1500")
        self.charge_replacements_input.setPlaceholderText("1:20; 3:50")
        layout.addLayout(fields)
        self.charge_hint = QLabel("")
        self.charge_hint.setWordWrap(True)
        layout.addWidget(self.charge_hint)
        self.suspend_extras = QCheckBox(tr("risk_suspend_extras"))
        layout.addWidget(self.suspend_extras)
        self.rate_toggle = QCheckBox(tr("risk_change_rate"))
        layout.addWidget(self.rate_toggle)
        self.rate_editor = RatePathEditor()
        self.rate_editor.setVisible(False)
        layout.addWidget(self.rate_editor)
        self.run_button = QPushButton(tr("risk_run"))
        self.run_button.setEnabled(False)
        layout.addWidget(self.run_button)
        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)
        self.cost_difference = QLabel("")
        self.mandatory_difference = QLabel("")
        self.maximum_mandatory = QLabel("")
        self.income_ratio = QLabel("")
        self.budget_excess = QLabel("")
        self.reserve_months = QLabel("")
        for label in (
            self.cost_difference,
            self.mandatory_difference,
            self.maximum_mandatory,
            self.income_ratio,
            self.budget_excess,
            self.reserve_months,
        ):
            label.setWordWrap(True)
            layout.addWidget(label)
        self.months_table = QTableWidget(0, 8)
        self.months_table.setObjectName("risk_months")
        self.months_table.setHorizontalHeaderLabels(tr_list("risk_headers"))
        self.months_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.months_table.setMinimumHeight(220)
        self.months_table.setVisible(False)
        layout.addWidget(self.months_table)
        self.sensitivity_notice = QLabel(tr("risk_grid_assumption"))
        self.sensitivity_notice.setWordWrap(True)
        layout.addWidget(self.sensitivity_notice)
        grid_fields = QFormLayout()
        self.first_control = QComboBox()
        self.second_control = QComboBox()
        self.first_axis_input = QLineEdit()
        self.second_axis_input = QLineEdit()
        self.sensitivity_metric = QComboBox()
        for metric in (
            "maximum_mandatory",
            "maximum_income_ratio",
            "maximum_budget_excess",
            "minimum_reserve_months",
        ):
            self.sensitivity_metric.addItem(tr(f"risk_grid_{metric}"), metric)
        grid_fields.addRow(tr("risk_grid_first_control"), self.first_control)
        grid_fields.addRow(tr("risk_grid_first_axis"), self.first_axis_input)
        grid_fields.addRow(tr("risk_grid_second_control"), self.second_control)
        grid_fields.addRow(tr("risk_grid_second_axis"), self.second_axis_input)
        grid_fields.addRow(tr("risk_grid_metric"), self.sensitivity_metric)
        layout.addLayout(grid_fields)
        self.sensitivity_button = QPushButton(tr("risk_grid_run"))
        self.sensitivity_button.setEnabled(False)
        layout.addWidget(self.sensitivity_button)
        self.sensitivity_error = QLabel("")
        self.sensitivity_error.setWordWrap(True)
        layout.addWidget(self.sensitivity_error)
        self.sensitivity_table = QTableWidget(0, 0)
        self.sensitivity_table.setObjectName("risk_sensitivity_grid")
        self.sensitivity_table.setMinimumHeight(220)
        self.sensitivity_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.sensitivity_table)
        self.run_button.clicked.connect(self._request)
        self.sensitivity_button.clicked.connect(self._request_sensitivity)
        self.suspend_extras.toggled.connect(self._inputs_changed)
        self.rate_toggle.toggled.connect(self._toggle_rate)
        self.rate_editor.changed.connect(self._controls_changed)
        for selector in (self.first_control, self.second_control, self.sensitivity_metric):
            selector.currentIndexChanged.connect(self._inputs_changed)
        for field in (self.first_axis_input, self.second_axis_input):
            field.textChanged.connect(self._inputs_changed)

    def set_scenario(self, snapshot: ScenarioSnapshot, name: str) -> None:
        self._snapshot = snapshot
        self.scenario_label.setText(tr("risk_scenario", name=name))
        self.charge_hint.setText(
            tr(
                "risk_charge_hint",
                charges="; ".join(
                    f"{index}: {charge.name or charge.category.value}"
                    for index, charge in enumerate(snapshot.charges, start=1)
                    if charge.cadence.value == "monthly"
                )
                or tr("risk_no_recurring_charges"),
            )
        )
        rate = snapshot.rate_plan
        first = rate.fixed_months + 1 if isinstance(rate, PeriodicallyFixedRate) else 1
        shockable = not isinstance(rate, FixedRate) and first <= snapshot.terms.term_months
        self.rate_toggle.setChecked(False)
        self.rate_toggle.setEnabled(shockable)
        if shockable:
            rows = rate_schedule(rate, snapshot.terms.term_months, snapshot.terms.start_date)
            controls = []
            last_rate = None
            for row in rows[first - 1 :]:
                if row.nominal_annual != last_rate:
                    controls.append(RateControl(row.period, row.nominal_annual))
                    last_rate = row.nominal_annual
            if len(controls) == 1 and first < snapshot.terms.term_months:
                controls.append(RateControl(first + 1, controls[0].nominal_annual))
            self.rate_editor.set_path(
                first_period=first,
                last_period=snapshot.terms.term_months,
                controls=tuple(controls),
            )
            self._controls_changed()
            if len(controls) > 1:
                self.first_axis_input.setText(str(controls[0].nominal_annual))
                self.second_axis_input.setText(str(controls[1].nominal_annual))
        else:
            self.first_control.clear()
            self.second_control.clear()
        self.error_label.clear()
        self.run_button.setEnabled(True)
        self._clear_result()

    def clear_scenario(self) -> None:
        self._snapshot = None
        self.scenario_label.setText(tr("risk_choose_scenario"))
        self.rate_toggle.setChecked(False)
        self.rate_toggle.setEnabled(False)
        self.first_control.clear()
        self.second_control.clear()
        self._inputs_changed()
        self.run_button.setEnabled(False)

    def _toggle_rate(self, checked: bool) -> None:
        self.rate_editor.setVisible(checked)
        self._inputs_changed()

    def _controls_changed(self) -> None:
        controls = self.rate_editor.controls()
        for selector in (self.first_control, self.second_control):
            previous = selector.currentIndex()
            selector.blockSignals(True)
            selector.clear()
            for index, control in enumerate(controls):
                selector.addItem(tr("break_even_month", month=control.period), index)
            selector.setCurrentIndex(min(previous, selector.count() - 1) if previous >= 0 else 0)
            selector.blockSignals(False)
        if self.second_control.count() > 1 and self.second_control.currentIndex() == 0:
            self.second_control.setCurrentIndex(1)
        self._inputs_changed()

    def _inputs_changed(self, *_args: object) -> None:
        self._clear_result()
        self.sensitivity_table.setRowCount(0)
        self.sensitivity_table.setColumnCount(0)
        self.sensitivity_error.clear()
        self.sensitivity_button.setEnabled(
            self._snapshot is not None
            and self.rate_toggle.isChecked()
            and self.first_control.count() >= 2
        )
        self.error_label.clear()
        self.inputs_changed.emit()

    def _clear_result(self) -> None:
        self.months_table.setRowCount(0)
        self.months_table.setVisible(False)
        for label in (
            self.cost_difference,
            self.mandatory_difference,
            self.maximum_mandatory,
            self.income_ratio,
            self.budget_excess,
            self.reserve_months,
        ):
            label.clear()

    @staticmethod
    def _amount(text: str, name: str) -> Decimal | None:
        if not text.strip():
            return None
        value = Decimal(text.strip().replace(",", "."))
        require_money(value, name)
        return value

    @staticmethod
    def _pairs(text: str) -> tuple[tuple[int, Decimal], ...]:
        if not text.strip():
            return ()
        pairs = []
        for entry in text.split(";"):
            month, amount = entry.strip().split(":", 1)
            parsed = Decimal(amount.strip().replace(",", "."))
            require_money(parsed, "stress amount")
            pairs.append((int(month.strip()), parsed))
        return tuple(pairs)

    def _collect_inputs(self) -> tuple[HouseholdInputs, StressAdjustments]:
        household = HouseholdInputs(
            monthly_income=self._amount(self.income_input.text(), "monthly_income"),
            fixed_expenses=self._amount(self.expenses_input.text(), "fixed_expenses"),
            liquid_reserves=self._amount(self.reserves_input.text(), "liquid_reserves"),
            monthly_loan_limit=self._amount(self.budget_input.text(), "monthly_loan_limit"),
        )
        income_pairs = self._pairs(self.income_path_input.text())
        charge_pairs = self._pairs(self.charge_replacements_input.text())
        reserve_reduction = self._amount(self.reserve_reduction_input.text(), "reserve_reduction")
        changes = StressAdjustments(
            rate_controls=self.rate_editor.controls() if self.rate_toggle.isChecked() else None,
            income_controls=(
                tuple(IncomeControl(month, amount) for month, amount in income_pairs)
                if income_pairs
                else None
            ),
            suspend_regular_extras=self.suspend_extras.isChecked(),
            recurring_charge_replacements=tuple(
                (index - 1, amount) for index, amount in charge_pairs
            ),
            reserve_reduction=reserve_reduction or Decimal("0.00"),
        )
        return household, changes

    def _request(self) -> None:
        if self._snapshot is None:
            return
        try:
            household, changes = self._collect_inputs()
        except (ValueError, InvalidOperation) as error:
            self.error_label.setText(tr("risk_input_error", detail=error))
            return
        self.error_label.clear()
        self.run_requested.emit(household, changes)

    @staticmethod
    def _axis(text: str) -> tuple[Decimal, ...]:
        parts = [part.strip().replace(",", ".") for part in text.split(";")]
        if any(not part for part in parts):
            raise ValueError("axis contains an empty value")
        values = tuple(Decimal(part) for part in parts)
        if any(not value.is_finite() or value < 0 for value in values):
            raise ValueError("axis rates must be finite and nonnegative")
        if any(left >= right for left, right in zip(values, values[1:], strict=False)):
            raise ValueError("axis rates must strictly increase")
        return values

    def _request_sensitivity(self) -> None:
        if self._snapshot is None:
            return
        try:
            household, changes = self._collect_inputs()
            first_values = self._axis(self.first_axis_input.text())
            second_values = self._axis(self.second_axis_input.text())
            if len(first_values) * len(second_values) > 225:
                raise ValueError("risk grid exceeds 225 cells")
            if self.first_control.currentIndex() == self.second_control.currentIndex():
                raise ValueError("choose two different control months")
            request = RiskGridRequest(
                household,
                changes,
                self.rate_editor.controls(),
                self.first_control.currentIndex(),
                self.second_control.currentIndex(),
                first_values,
                second_values,
            )
        except (ValueError, InvalidOperation) as error:
            self.sensitivity_error.setText(tr("risk_grid_input_error", detail=error))
            return
        self.sensitivity_error.clear()
        self.sensitivity_requested.emit(request)

    def set_sensitivity_grid(self, grid: RiskSensitivityGrid) -> None:
        self.sensitivity_button.setEnabled(True)
        self.sensitivity_error.clear()
        self.sensitivity_table.setRowCount(len(grid.first_values))
        self.sensitivity_table.setColumnCount(len(grid.second_values))
        self.sensitivity_table.setVerticalHeaderLabels(tuple(str(v) for v in grid.first_values))
        self.sensitivity_table.setHorizontalHeaderLabels(tuple(str(v) for v in grid.second_values))
        metric = str(self.sensitivity_metric.currentData())
        indicators = [getattr(cell, metric) for row in grid.cells for cell in row]
        available = [item.value for item in indicators if item.value is not None]
        minimum = min(available) if available else Decimal("0")
        maximum = max(available) if available else Decimal("0")
        for row, cells in enumerate(grid.cells):
            for column, cell in enumerate(cells):
                indicator = getattr(cell, metric)
                label = (
                    f"{indicator.value} (m. {indicator.period})"
                    if indicator.value is not None
                    else "N/D"
                )
                item = QTableWidgetItem(label)
                if indicator.value is None:
                    item.setBackground(QColor("#DDDDDD"))
                    item.setToolTip(indicator.reason or cell.reason or "N/D")
                else:
                    shade = (
                        float((indicator.value - minimum) / (maximum - minimum))
                        if maximum > minimum
                        else 0.5
                    )
                    item.setBackground(
                        QColor.fromRgb(230 - round(70 * shade), 240 - round(40 * shade), 250)
                    )
                self.sensitivity_table.setItem(row, column, item)

    def show_sensitivity_error(self, message: str) -> None:
        self.sensitivity_error.setText(tr("risk_grid_run_error", detail=message))
        self.sensitivity_button.setEnabled(
            self._snapshot is not None and self.rate_toggle.isChecked()
        )

    @staticmethod
    def _indicator(label: str, indicator: RiskIndicator) -> str:
        if indicator.value is None:
            return f"{label}: N/D ({indicator.reason})"
        return f"{label}: {indicator.value} (miesiąc {indicator.period})"

    def set_outcome(self, outcome: StressOutcome) -> None:
        self.error_label.clear()
        self.run_button.setEnabled(True)
        self.cost_difference.setText(
            tr("risk_cost_difference", value=f"{outcome.financing_cost_difference:.2f}")
        )
        self.mandatory_difference.setText(
            tr(
                "risk_mandatory_difference",
                value=f"{outcome.maximum_mandatory_burden_difference:.2f}",
            )
        )
        self.maximum_mandatory.setText(
            self._indicator(tr("risk_max_mandatory"), outcome.risk.maximum_mandatory)
        )
        self.income_ratio.setText(
            self._indicator(tr("risk_max_income_ratio"), outcome.risk.maximum_income_ratio)
        )
        self.budget_excess.setText(
            self._indicator(tr("risk_max_budget_excess"), outcome.risk.maximum_budget_excess)
        )
        self.reserve_months.setText(
            self._indicator(tr("risk_min_reserve"), outcome.risk.minimum_reserve_months)
        )
        self.months_table.setRowCount(len(outcome.risk.months))
        self.months_table.setVisible(True)
        for index, (month, row) in enumerate(
            zip(outcome.risk.months, outcome.stressed.rows, strict=True)
        ):
            values = (
                str(month.period),
                row.payment_date.isoformat(),
                f"{month.mandatory_with_charges:.2f}",
                f"{month.actual_outflow:.2f}",
                str(month.income) if month.income is not None else "N/D",
                str(month.income_ratio) if month.income_ratio is not None else "N/D",
                str(month.budget_excess) if month.budget_excess is not None else "N/D",
                str(month.reserve_months) if month.reserve_months is not None else "N/D",
            )
            for column, value in enumerate(values):
                self.months_table.setItem(index, column, QTableWidgetItem(value))

    def show_error(self, message: str) -> None:
        self.error_label.setText(tr("risk_run_error", detail=message))
        self.run_button.setEnabled(self._snapshot is not None)
