"""Explicit inflation and discount assumptions with a numeric cash-flow table."""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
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

from loansim.analysis.time_value import TimeValueResult, validate_annual_effective_rate
from loansim.data.repository import SavedScenario
from loansim.gui.strings import tr, tr_list


def _cent_text(value: Decimal) -> str:
    if abs(value) >= Decimal("1e15"):
        return f"≈{value:.11E}"
    with localcontext() as context:
        context.prec = max(50, len(value.as_tuple().digits) + 2, value.adjusted() + 3)
        context.rounding = ROUND_HALF_UP
        return f"{value.quantize(Decimal('0.01')):.2f}"


class TimeValueView(QScrollArea):
    """Collect explicit rates and show signed net values without ranking."""

    run_requested = Signal(object, object)
    inputs_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._result: TimeValueResult | None = None
        self._available = False
        self._export_allowed = True
        content = QWidget()
        layout = QVBoxLayout(content)
        self.scenario_label = QLabel(tr("time_value_choose_scenario"))
        self.scenario_label.setWordWrap(True)
        layout.addWidget(self.scenario_label)
        self.notice = QLabel(tr("time_value_notice"))
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        fields = QFormLayout()
        self.inflation_input = QLineEdit()
        self.inflation_input.setObjectName("time_value_inflation")
        self.inflation_input.setMaxLength(40)
        self.inflation_input.setPlaceholderText("0.02")
        self.discount_input = QLineEdit()
        self.discount_input.setObjectName("time_value_discount")
        self.discount_input.setMaxLength(40)
        self.discount_input.setPlaceholderText("0.05")
        fields.addRow(tr("time_value_inflation_label"), self.inflation_input)
        fields.addRow(tr("time_value_discount_label"), self.discount_input)
        layout.addLayout(fields)
        self.run_button = QPushButton(tr("time_value_run"))
        self.run_button.setEnabled(False)
        layout.addWidget(self.run_button)
        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)
        self.nominal_result = QLabel("")
        self.inflation_result = QLabel("")
        self.present_result = QLabel("")
        for label in (self.nominal_result, self.inflation_result, self.present_result):
            label.setWordWrap(True)
            layout.addWidget(label)
        self.periods_table = QTableWidget(0, 4)
        self.periods_table.setObjectName("time_value_periods")
        self.periods_table.setAccessibleName(tr("time_value_table_name"))
        self.periods_table.setHorizontalHeaderLabels(tr_list("time_value_headers"))
        self.periods_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.periods_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        layout.addWidget(self.periods_table)
        self.export_pdf_button = QPushButton(tr("export_pdf"))
        self.export_xlsx_button = QPushButton(tr("export_xlsx"))
        layout.addWidget(self.export_pdf_button)
        layout.addWidget(self.export_xlsx_button)
        self.setWidgetResizable(True)
        self.setWidget(content)
        self.set_export_enabled(True)
        self.inflation_input.textChanged.connect(self._inputs_changed)
        self.discount_input.textChanged.connect(self._inputs_changed)
        self.run_button.clicked.connect(self._request)

    def set_scenario(self, record: SavedScenario) -> None:
        self._available = True
        self.scenario_label.setText(
            tr("time_value_scenario", name=record.name, version=record.engine_version)
        )
        self.run_button.setEnabled(True)
        self.error_label.clear()
        self.clear_result()

    def mark_unavailable(self, reason: str) -> None:
        self._available = False
        self.scenario_label.setText(reason)
        self.run_button.setEnabled(False)
        self.error_label.clear()
        self.clear_result()

    def clear_result(self) -> None:
        self._result = None
        self.nominal_result.clear()
        self.inflation_result.clear()
        self.present_result.clear()
        self.periods_table.setRowCount(0)
        self.set_export_enabled(self._export_allowed)

    def set_export_enabled(self, allowed: bool) -> None:
        self._export_allowed = allowed
        enabled = allowed and self._result is not None
        self.export_pdf_button.setEnabled(enabled)
        self.export_xlsx_button.setEnabled(enabled)

    def _inputs_changed(self) -> None:
        self.error_label.clear()
        self.clear_result()
        self.inputs_changed.emit()

    def _request(self) -> None:
        if not self._available:
            return
        try:
            inflation = Decimal(self.inflation_input.text().strip().replace(",", "."))
            discount = Decimal(self.discount_input.text().strip().replace(",", "."))
            validate_annual_effective_rate(inflation, "inflation")
            validate_annual_effective_rate(discount, "discount")
        except (InvalidOperation, ValueError):
            self.error_label.setText(tr("time_value_invalid_rates"))
            return
        self.error_label.clear()
        self.run_requested.emit(inflation, discount)

    def set_result(self, outcome: TimeValueResult) -> None:
        self._result = outcome
        self.error_label.clear()
        self.nominal_result.setText(
            tr("time_value_nominal_result", amount=_cent_text(outcome.nominal_financing_cost))
        )
        self.inflation_result.setText(
            tr("time_value_inflation_result", amount=_cent_text(outcome.inflation_adjusted_cost))
        )
        self.present_result.setText(
            tr("time_value_present_result", amount=_cent_text(outcome.present_value_cost))
        )
        initial = outcome.upfront_credit_outflow - outcome.net_loan_proceeds
        table_rows = ((0, initial, initial, initial),) + tuple(
            (
                row.period,
                row.credit_cash_outflow,
                row.inflation_adjusted_outflow,
                row.discounted_outflow,
            )
            for row in outcome.rows
        )
        self.periods_table.setRowCount(len(table_rows))
        for row_index, values in enumerate(table_rows):
            for column, value in enumerate(values):
                text = _cent_text(value) if isinstance(value, Decimal) else str(value)
                item = QTableWidgetItem(text)
                item.setToolTip(str(value))
                self.periods_table.setItem(row_index, column, item)
        self.set_export_enabled(self._export_allowed)

    def show_error(self, _message: str) -> None:
        self.error_label.setText(tr("time_value_analysis_failed"))
        self.clear_result()
