"""Explicit finite search and three-objective Pareto display."""

from decimal import Decimal, InvalidOperation
from math import prod

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFormLayout,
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

from loansim.analysis.optimization import (
    SearchCandidate,
    SearchConstraints,
    SearchResult,
    SearchSpace,
)
from loansim.core.models import InstallmentType, require_money
from loansim.core.rates import RatePlan
from loansim.data.codec import ScenarioSnapshot
from loansim.gui.strings import tr, tr_list


class ParetoChart(QWidget):
    """Cost versus initial cash; the mandatory-payment objective stays in the table."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(220)
        self.setAccessibleName(tr("optimization_chart_name"))
        self._candidates: tuple[SearchCandidate, ...] = ()
        self._frontier: frozenset[str] = frozenset()

    def set_result(self, result: SearchResult) -> None:
        self._candidates = tuple(
            candidate
            for candidate in result.candidates
            if candidate.infeasible_reason is None
            and candidate.financing_cost is not None
            and candidate.initial_cash is not None
        )
        self._frontier = frozenset(result.pareto_ids)
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("white"))
        painter.setPen(QPen(QColor("#555555"), 1))
        left, top, right, bottom = 65, 15, self.width() - 20, self.height() - 35
        painter.drawLine(left, bottom, right, bottom)
        painter.drawLine(left, top, left, bottom)
        painter.drawText(left, self.height() - 5, tr("optimization_cost_axis"))
        painter.drawText(left + 5, top + 12, tr("optimization_cash_axis"))
        if self._candidates:
            costs = [item.financing_cost for item in self._candidates]
            cash = [item.initial_cash for item in self._candidates]
            finite_costs = [item for item in costs if item is not None]
            finite_cash = [item for item in cash if item is not None]
            low_cost, high_cost = min(finite_costs), max(finite_costs)
            low_cash, high_cash = min(finite_cash), max(finite_cash)
            span_cost = high_cost - low_cost or Decimal("1")
            span_cash = high_cash - low_cash or Decimal("1")
            for item in self._candidates:
                if item.financing_cost is None or item.initial_cash is None:
                    continue
                x = left + round(
                    float((item.financing_cost - low_cost) / span_cost) * (right - left)
                )
                y = bottom - round(
                    float((item.initial_cash - low_cash) / span_cash) * (bottom - top)
                )
                painter.setBrush(QColor("#19569A" if item.key in self._frontier else "#AAAAAA"))
                painter.setPen(QPen(QColor("#183958"), 1))
                painter.drawEllipse(x - 5, y - 5, 10, 10)
        painter.end()


class OptimizationView(QWidget):
    """Only run user-specified finite axes; show infeasibility and Pareto values."""

    run_requested = Signal(object, object)
    inputs_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._snapshot: ScenarioSnapshot | None = None
        self._rate_choices: tuple[tuple[str, RatePlan], ...] = ()
        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        layout = QVBoxLayout(content)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        self.scenario_label = QLabel(tr("optimization_choose_scenario"))
        layout.addWidget(self.scenario_label)
        self.notice = QLabel(tr("optimization_assumption"))
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        fields = QFormLayout()
        self.down_payments_input = QLineEdit()
        self.terms_input = QLineEdit()
        self.extras_input = QLineEdit()
        for key, widget in (
            ("optimization_down_payments", self.down_payments_input),
            ("optimization_terms", self.terms_input),
            ("optimization_extras", self.extras_input),
        ):
            widget.setObjectName(key)
            fields.addRow(tr(key), widget)
            widget.textChanged.connect(self._inputs_changed)
        self.annuity_check = QCheckBox(tr("installment_annuity"))
        self.declining_check = QCheckBox(tr("installment_declining"))
        fields.addRow(tr("optimization_installments"), self.annuity_check)
        fields.addRow("", self.declining_check)
        self.rate_list = QListWidget()
        self.rate_list.setObjectName("optimization_rate_plans")
        self.rate_list.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        self.rate_list.setMaximumHeight(110)
        fields.addRow(tr("optimization_rate_plans"), self.rate_list)
        self.max_outflow_input = QLineEdit()
        self.max_mandatory_input = QLineEdit()
        self.max_cash_input = QLineEdit()
        for key, widget in (
            ("optimization_max_outflow", self.max_outflow_input),
            ("optimization_max_mandatory", self.max_mandatory_input),
            ("optimization_max_cash", self.max_cash_input),
        ):
            widget.setObjectName(key)
            fields.addRow(tr(key), widget)
            widget.textChanged.connect(self._inputs_changed)
        layout.addLayout(fields)
        self.combination_count = QLabel("")
        layout.addWidget(self.combination_count)
        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)
        self.run_button = QPushButton(tr("optimization_run"))
        self.run_button.setEnabled(False)
        layout.addWidget(self.run_button)
        self.pareto_chart = ParetoChart()
        layout.addWidget(self.pareto_chart)
        self.results_table = QTableWidget(0, 12)
        self.results_table.setObjectName("optimization_results")
        self.results_table.setHorizontalHeaderLabels(tr_list("optimization_headers"))
        self.results_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.results_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.results_table.setMinimumHeight(220)
        layout.addWidget(self.results_table)
        self.annuity_check.toggled.connect(self._inputs_changed)
        self.declining_check.toggled.connect(self._inputs_changed)
        self.rate_list.itemSelectionChanged.connect(self._inputs_changed)
        self.run_button.clicked.connect(self._request)

    def set_scenario(
        self,
        snapshot: ScenarioSnapshot,
        name: str,
        rate_choices: tuple[tuple[str, RatePlan], ...],
    ) -> None:
        self._snapshot = snapshot
        self._rate_choices = rate_choices
        self.scenario_label.setText(tr("optimization_scenario", name=name))
        self.down_payments_input.setText(
            str(snapshot.terms.down_payment) if snapshot.terms.down_payment is not None else ""
        )
        self.terms_input.setText(str(snapshot.terms.term_months))
        self.extras_input.setText(str(snapshot.overpayments.regular_amount))
        self.annuity_check.setChecked(snapshot.terms.installment_type is InstallmentType.ANNUITY)
        self.declining_check.setChecked(
            snapshot.terms.installment_type is InstallmentType.DECLINING
        )
        self.rate_list.clear()
        for index, (label, _plan) in enumerate(rate_choices):
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, index)
            self.rate_list.addItem(item)
            if index == 0:
                item.setSelected(True)
        self._inputs_changed()

    def clear_scenario(self) -> None:
        self._snapshot = None
        self._rate_choices = ()
        self.scenario_label.setText(tr("optimization_choose_scenario"))
        self.rate_list.clear()
        self._inputs_changed()
        self.run_button.setEnabled(False)
        self.error_label.clear()

    @staticmethod
    def _decimals(text: str, *, money: bool) -> tuple[Decimal, ...]:
        parts = [part.strip().replace(",", ".") for part in text.split(";")]
        if not parts or any(not part for part in parts):
            raise ValueError("enter semicolon-separated values")
        values = tuple(Decimal(part) for part in parts)
        if money:
            for value in values:
                require_money(value, "search axis value")
        return values

    @staticmethod
    def _optional_money(text: str) -> Decimal | None:
        if not text.strip():
            return None
        amount = Decimal(text.strip().replace(",", "."))
        return require_money(amount, "search limit")

    def _space_and_limits(self) -> tuple[SearchSpace, SearchConstraints]:
        down_payments = self._decimals(self.down_payments_input.text(), money=True)
        terms = tuple(int(part.strip()) for part in self.terms_input.text().split(";"))
        extras = self._decimals(self.extras_input.text(), money=True)
        installments = tuple(
            kind
            for selected, kind in (
                (self.annuity_check.isChecked(), InstallmentType.ANNUITY),
                (self.declining_check.isChecked(), InstallmentType.DECLINING),
            )
            if selected
        )
        plans = tuple(
            self._rate_choices[item.data(Qt.ItemDataRole.UserRole)][1]
            for item in self.rate_list.selectedItems()
        )
        if not installments or not plans:
            raise ValueError("select an installment type and at least one rate plan")
        space = SearchSpace(down_payments, terms, installments, plans, extras)
        limits = SearchConstraints(
            max_monthly_outflow=self._optional_money(self.max_outflow_input.text()),
            max_mandatory=self._optional_money(self.max_mandatory_input.text()),
            max_initial_cash=self._optional_money(self.max_cash_input.text()),
        )
        return space, limits

    def _inputs_changed(self, *_args: object) -> None:
        self.results_table.setRowCount(0)
        self.pareto_chart.set_result(SearchResult(0, (), ()))
        self.inputs_changed.emit()
        try:
            space, _limits = self._space_and_limits()
            count = prod(
                len(axis)
                for axis in (
                    space.down_payments,
                    space.term_months,
                    space.installment_types,
                    space.rate_plans,
                    space.monthly_extras,
                )
            )
        except (ValueError, InvalidOperation, IndexError):
            self.combination_count.setText(tr("optimization_count_unavailable"))
            self.run_button.setEnabled(False)
            return
        self.combination_count.setText(tr("optimization_count", count=count))
        self.run_button.setEnabled(self._snapshot is not None and count <= 1000)
        if count > 1000:
            self.error_label.setText(tr("optimization_too_many"))
        else:
            self.error_label.clear()

    def _request(self) -> None:
        if self._snapshot is None:
            return
        try:
            space, limits = self._space_and_limits()
        except (ValueError, InvalidOperation, IndexError) as error:
            self.error_label.setText(tr("optimization_input_error", detail=error))
            return
        self.error_label.clear()
        self.run_requested.emit(space, limits)

    def set_result(self, result: SearchResult) -> None:
        self.run_button.setEnabled(True)
        self.error_label.clear()
        self.pareto_chart.set_result(result)
        self.results_table.setRowCount(len(result.candidates))
        frontier = set(result.pareto_ids)
        cheapest = set(result.cheapest_within_down_payment_ids)
        for row, candidate in enumerate(result.candidates):
            status = (
                tr("optimization_unavailable")
                if candidate.infeasible_reason is not None
                else tr("optimization_pareto")
                if candidate.key in frontier
                else tr("optimization_feasible")
            )
            if candidate.key in cheapest:
                status += "; " + tr("optimization_group_cheapest")
            if candidate.conditional:
                status += "; " + tr("optimization_conditional")
            values = (
                candidate.key,
                f"{candidate.down_payment:.2f}",
                str(candidate.term_months),
                tr(f"installment_{candidate.installment_type.value}"),
                str(candidate.rate_plan),
                f"{candidate.monthly_extra:.2f}",
                str(candidate.financing_cost) if candidate.financing_cost is not None else "N/D",
                str(candidate.initial_cash) if candidate.initial_cash is not None else "N/D",
                str(candidate.max_mandatory) if candidate.max_mandatory is not None else "N/D",
                str(candidate.max_monthly_outflow)
                if candidate.max_monthly_outflow is not None
                else "N/D",
                str(candidate.effective_months)
                if candidate.effective_months is not None
                else "N/D",
                status,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if candidate.infeasible_reason is not None:
                    item.setToolTip(candidate.infeasible_reason)
                self.results_table.setItem(row, column, item)

    def show_error(self, message: str) -> None:
        self.error_label.setText(tr("optimization_run_error", detail=message))
        self.run_button.setEnabled(self._snapshot is not None)
