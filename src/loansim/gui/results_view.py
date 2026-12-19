"""Auditable single-scenario totals, payment rows, and balance chart."""

from importlib.metadata import version

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from loansim.core.amortization import SimulationResult
from loansim.gui.chart import BalanceChart
from loansim.gui.strings import tr, tr_list


class ResultsView(QScrollArea):
    def __init__(self) -> None:
        super().__init__()
        self._has_result = False
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 16, 18, 20)
        layout.setSpacing(12)
        self.scenario_name = QLabel(tr("result_heading"))
        self.scenario_name.setObjectName("result_scenario_name")
        self.scenario_name.setWordWrap(True)
        title_font = QFont(self.scenario_name.font())
        title_font.setBold(True)
        title_font.setPointSizeF(max(13.0, title_font.pointSizeF() * 1.35))
        self.scenario_name.setFont(title_font)
        layout.addWidget(self.scenario_name)
        self.result_state = QLabel(tr("result_empty"))
        self.result_state.setObjectName("result_state")
        self.result_state.setWordWrap(True)
        layout.addWidget(self.result_state)
        self.notice = QLabel(tr("estimate_notice"))
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)

        overview = QGridLayout()
        overview.setHorizontalSpacing(24)
        overview.setVerticalSpacing(12)

        def metric(row: int, column: int, key: str, object_name: str) -> tuple[QLabel, QLabel]:
            section = QWidget()
            section_layout = QVBoxLayout(section)
            section_layout.setContentsMargins(0, 0, 0, 0)
            section_layout.setSpacing(2)
            heading = QLabel(tr(key))
            heading.setWordWrap(True)
            value = QLabel(tr("empty"))
            value.setObjectName(object_name)
            value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            value_font = QFont(value.font())
            value_font.setBold(True)
            value_font.setPointSizeF(max(12.0, value_font.pointSizeF() * 1.2))
            value.setFont(value_font)
            section_layout.addWidget(heading)
            section_layout.addWidget(value)
            overview.addWidget(section, row, column)
            return heading, value

        self.first_payment_heading, self.first_payment = metric(
            0, 0, "first_payment_heading", "first_payment"
        )
        self.financing_cost_heading, self.financing_cost = metric(
            0, 1, "overview_financing_cost", "financing_cost"
        )
        _, self.duration = metric(1, 0, "summary_duration", "duration")
        _, self.initial_rate = metric(1, 1, "initial_rate_heading", "initial_rate")
        overview.setColumnStretch(0, 1)
        overview.setColumnStretch(1, 1)
        layout.addLayout(overview)
        self.payment_context = QLabel(tr("payment_context"))
        self.payment_context.setWordWrap(True)
        layout.addWidget(self.payment_context)

        self.save_button = QPushButton(tr("save"))
        self.save_button.setObjectName("save_scenario")
        self.save_button.setEnabled(False)
        layout.addWidget(self.save_button)
        export_actions = QHBoxLayout()
        self.export_pdf_button = QPushButton(tr("export_pdf"))
        self.export_pdf_button.setObjectName("export_current_pdf")
        self.export_pdf_button.setEnabled(False)
        export_actions.addWidget(self.export_pdf_button)
        self.export_xlsx_button = QPushButton(tr("export_xlsx"))
        self.export_xlsx_button.setObjectName("export_current_xlsx")
        self.export_xlsx_button.setEnabled(False)
        export_actions.addWidget(self.export_xlsx_button)
        layout.addLayout(export_actions)

        chart_heading = QLabel(tr("balance_chart_heading"))
        chart_font = QFont(chart_heading.font())
        chart_font.setBold(True)
        chart_heading.setFont(chart_font)
        layout.addWidget(chart_heading)
        self.chart = BalanceChart()
        layout.addWidget(self.chart)

        self.details_button = QToolButton()
        self.details_button.setObjectName("result_details_toggle")
        self.details_button.setText(tr("result_details"))
        self.details_button.setCheckable(True)
        self.details_button.setArrowType(Qt.ArrowType.RightArrow)
        self.details_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        layout.addWidget(self.details_button)
        self.details_panel = QWidget()
        details_layout = QVBoxLayout(self.details_panel)
        details_layout.setContentsMargins(0, 0, 0, 0)
        details_layout.setSpacing(10)
        summary = QGridLayout()
        summary.setHorizontalSpacing(16)
        summary.setColumnStretch(0, 1)
        self.total_interest = QLabel(tr("empty"))
        self.total_interest.setObjectName("total_interest")
        self.total_financing_charges = QLabel(tr("empty"))
        self.lender_repayments = QLabel(tr("empty"))
        self.cash_outflow = QLabel(tr("empty"))
        self.lifetime_outflow = QLabel(tr("empty"))
        self.ltv = QLabel(tr("empty"))
        self.acquisition_cost = QLabel(tr("empty"))
        self.interest_savings = QLabel(tr("empty"))
        self.nominal_cost = QLabel(tr("empty"))
        for row, (key, value) in enumerate(
            (
                ("summary_interest", self.total_interest),
                ("summary_charges", self.total_financing_charges),
                ("summary_lender", self.lender_repayments),
                ("summary_cash", self.cash_outflow),
                ("summary_lifetime", self.lifetime_outflow),
                ("summary_ltv", self.ltv),
                ("summary_acquisition", self.acquisition_cost),
                ("summary_savings", self.interest_savings),
                ("summary_nominal_cost", self.nominal_cost),
            )
        ):
            heading = QLabel(tr(key))
            heading.setWordWrap(True)
            summary.addWidget(heading, row, 0)
            summary.addWidget(value, row, 1)
        details_layout.addLayout(summary)
        self.rate_label = QLabel(tr("empty"))
        self.rate_heading = QLabel(tr("rate_heading"))
        self.rate_heading.setWordWrap(True)
        details_layout.addWidget(self.rate_heading)
        details_layout.addWidget(self.rate_label)
        self.engine_info = QLabel(tr("empty"))
        self.engine_info.setObjectName("engine_info")
        self.engine_info.setWordWrap(True)
        details_layout.addWidget(self.engine_info)
        self.risk_button = QPushButton(tr("risk_open"))
        self.risk_button.setObjectName("open_risk")
        self.risk_button.setEnabled(False)
        analysis_actions = QHBoxLayout()
        analysis_actions.addWidget(self.risk_button)
        self.optimization_button = QPushButton(tr("optimization_open"))
        self.optimization_button.setObjectName("open_optimization")
        self.optimization_button.setEnabled(False)
        analysis_actions.addWidget(self.optimization_button)
        details_layout.addLayout(analysis_actions)
        self.schedule = QTableWidget(0, 13)
        self.schedule.setObjectName("payment_schedule")
        self.schedule.setHorizontalHeaderLabels(tr_list("schedule_headers"))
        self.schedule.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.schedule.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.schedule.setMinimumHeight(260)
        details_layout.addWidget(self.schedule)
        self.details_panel.setVisible(False)
        self.details_button.toggled.connect(self.details_panel.setVisible)
        self.details_button.toggled.connect(
            lambda checked: self.details_button.setArrowType(
                Qt.ArrowType.DownArrow if checked else Qt.ArrowType.RightArrow
            )
        )
        layout.addWidget(self.details_panel)
        self.setWidgetResizable(True)
        self.setWidget(content)

    def set_result(
        self,
        result: SimulationResult,
        *,
        engine_version: str | None = None,
        scenario_color: str = "#3355AA",
        scenario_name: str | None = None,
    ) -> None:
        self._has_result = True
        self.result_state.hide()
        self.set_scenario_name(scenario_name or tr("result_heading"))
        self.first_payment.setText(
            f"{result.rows[0].mandatory_payment:.2f} PLN" if result.rows else tr("empty")
        )
        self.initial_rate.setText(f"{result.initial_nominal_annual * 100:.2f}%")
        self.total_interest.setText(f"{result.total_interest:.2f} PLN")
        self.total_financing_charges.setText(f"{result.total_financing_charges:.2f} PLN")
        self.financing_cost.setText(f"{result.financing_cost:.2f} PLN")
        self.nominal_cost.setText(f"{result.total_nominal_loan_cost:.2f} PLN")
        self.cash_outflow.setText(f"{result.total_cash_outflow:.2f} PLN")
        self.lender_repayments.setText(f"{result.total_lender_repayments:.2f} PLN")
        self.lifetime_outflow.setText(
            f"{result.lifetime_buyer_cash_outflow:.2f} PLN"
            if result.lifetime_buyer_cash_outflow is not None
            else tr("empty")
        )
        self.duration.setText(
            tr(
                "duration_value",
                effective=result.effective_months,
                contractual=result.contractual_months,
            )
        )
        self.ltv.setText(f"{result.ltv * 100:.2f}%" if result.ltv is not None else tr("empty"))
        self.acquisition_cost.setText(
            f"{result.total_property_acquisition_cost:.2f} PLN"
            if result.total_property_acquisition_cost is not None
            else tr("empty")
        )
        self.interest_savings.setText(
            f"{result.interest_savings:.2f} PLN"
            if result.interest_savings is not None
            else tr("empty")
        )
        self.rate_label.setText(
            f"{result.initial_nominal_annual * 100:.2f}% / "
            f"{result.initial_effective_annual * 100:.2f}%"
        )
        saved_version = engine_version or version("loansim")
        if saved_version != version("loansim"):
            self.engine_info.setText(
                tr("engine_old", version=saved_version, convention=result.convention_id)
            )
        else:
            self.engine_info.setText(
                tr("engine_current", version=saved_version, convention=result.convention_id)
            )
        self.notice.setText(tr("estimate_notice"))
        self.notice.setToolTip(result.estimate_notice)
        self.chart.set_color(scenario_color)
        self.chart.set_result(result)
        self.schedule.setRowCount(len(result.rows))
        for row_index, row in enumerate(result.rows):
            values = (
                row.period,
                row.payment_date.isoformat(),
                f"{row.nominal_annual * 100:.2f}%",
                row.interest,
                row.mandatory_principal,
                row.mandatory_payment,
                row.requested_extra,
                row.applied_extra,
                row.charge_outflow,
                row.actual_cash_outflow,
                row.closing_balance,
                tr(f"rate_source_{row.rate_source_kind}"),
                row.rate_detail.source_name,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                item.setToolTip(str(value))
                self.schedule.setItem(row_index, column, item)
        self.save_button.setEnabled(True)
        self.export_pdf_button.setEnabled(True)
        self.export_xlsx_button.setEnabled(True)
        self.risk_button.setEnabled(True)
        self.optimization_button.setEnabled(True)

    def set_scenario_name(self, name: str) -> None:
        self.scenario_name.setText(name)
        self.scenario_name.setToolTip(name)

    def invalidate(self) -> None:
        if self._has_result:
            self.result_state.setText(tr("result_stale"))
            self.result_state.show()
        self.save_button.setEnabled(False)
        self.export_pdf_button.setEnabled(False)
        self.export_xlsx_button.setEnabled(False)
        self.risk_button.setEnabled(False)
        self.optimization_button.setEnabled(False)

    def clear_result(self) -> None:
        """Remove a previous scenario's display before a new draft is calculated."""
        self.invalidate()
        self._has_result = False
        self.result_state.setText(tr("result_empty"))
        self.result_state.show()
        self.set_scenario_name(tr("result_heading"))
        for label in (
            self.first_payment,
            self.initial_rate,
            self.total_interest,
            self.total_financing_charges,
            self.financing_cost,
            self.lender_repayments,
            self.cash_outflow,
            self.lifetime_outflow,
            self.duration,
            self.ltv,
            self.acquisition_cost,
            self.interest_savings,
            self.nominal_cost,
            self.rate_label,
            self.engine_info,
        ):
            label.setText(tr("empty"))
        self.notice.setText(tr("template_result_pending"))
        self.notice.setToolTip("")
        self.chart.clear_result()
        self.schedule.setRowCount(0)
