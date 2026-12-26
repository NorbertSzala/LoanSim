"""Local rate-series selection and observable monthly backtest inputs."""

from datetime import date

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from loansim.gui.strings import tr
from loansim.providers.models import RateSeries, SeriesObservation


class HistoricalView(QScrollArea):
    import_requested = Signal()
    delete_requested = Signal(str)
    run_requested = Signal(str, str)
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        content = QWidget()
        layout = QVBoxLayout(content)
        intro = QLabel(tr("historical_intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        form = QVBoxLayout()
        self.series_combo = QComboBox()
        self.series_combo.setObjectName("historical_series")
        self.series_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.series_combo.setMinimumContentsLength(8)
        self.series_combo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        series_label = QLabel(tr("historical_series"))
        series_label.setWordWrap(True)
        series_label.setBuddy(self.series_combo)
        form.addWidget(series_label)
        form.addWidget(self.series_combo)
        self.start_date = QLineEdit(date.today().isoformat())
        self.start_date.setObjectName("historical_start_date")
        start_label = QLabel(tr("historical_start_date"))
        start_label.setWordWrap(True)
        start_label.setBuddy(self.start_date)
        form.addWidget(start_label)
        form.addWidget(self.start_date)
        layout.addLayout(form)
        buttons = QVBoxLayout()
        self.import_button = QPushButton(tr("historical_import_short"))
        self.import_button.setAccessibleName(tr("historical_import"))
        self.import_button.setToolTip(tr("historical_import"))
        self.delete_button = QPushButton(tr("historical_delete"))
        self.run_button = QPushButton(tr("historical_run"))
        buttons.addWidget(self.import_button)
        buttons.addWidget(self.delete_button)
        buttons.addWidget(self.run_button)
        layout.addLayout(buttons)
        self.message = QLabel(tr("historical_unverified"))
        self.message.setWordWrap(True)
        self.message.setObjectName("historical_message")
        layout.addWidget(self.message)
        self.selected_table = QTableWidget(0, 5)
        self.selected_table.setObjectName("historical_selected")
        self.selected_table.setHorizontalHeaderLabels(
            [
                tr("historical_period"),
                tr("historical_observed"),
                tr("historical_published"),
                tr("historical_percent"),
                tr("historical_kind"),
            ]
        )
        self.selected_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        header = self.selected_table.horizontalHeader()
        rate_heading = self.selected_table.horizontalHeaderItem(3)
        assert rate_heading is not None
        rate_heading.setSizeHint(
            QSize(header.fontMetrics().horizontalAdvance(rate_heading.text()) + 16, 0)
        )
        self.selected_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.selected_table.setMinimumWidth(0)
        self.selected_table.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        layout.addWidget(self.selected_table)
        self.setWidgetResizable(True)
        self.setWidget(content)
        self.import_button.clicked.connect(self.import_requested.emit)
        self.delete_button.clicked.connect(self._delete)
        self.run_button.clicked.connect(self._run)
        self.start_date.textChanged.connect(lambda _text: self.changed.emit())
        self.series_combo.currentIndexChanged.connect(lambda _index: self.changed.emit())
        self.series_combo.currentIndexChanged.connect(self._sync_series_tooltip)

    def _sync_series_tooltip(self, index: int) -> None:
        self.series_combo.setToolTip(
            self.series_combo.itemData(index, Qt.ItemDataRole.ToolTipRole) if index >= 0 else ""
        )

    def set_series(self, series: tuple[RateSeries, ...], *, selected: str | None = None) -> None:
        previous = selected or self.series_combo.currentData()
        self.series_combo.blockSignals(True)
        self.series_combo.clear()
        for item in series:
            self.series_combo.addItem(
                f"{item.index_name} {item.tenor} · {item.source_name} · {item.content_sha256[:12]}",
                item.content_sha256,
            )
            index = self.series_combo.count() - 1
            self.series_combo.setItemData(
                index,
                f"{item.index_name} {item.tenor}\n"
                f"{item.source_name}\nSHA-256: {item.content_sha256}",
                Qt.ItemDataRole.ToolTipRole,
            )
        index = self.series_combo.findData(previous)
        if index >= 0:
            self.series_combo.setCurrentIndex(index)
        self._sync_series_tooltip(self.series_combo.currentIndex())
        self.series_combo.blockSignals(False)
        enabled = bool(series)
        self.delete_button.setEnabled(enabled)
        self.run_button.setEnabled(enabled)

    def show_selected(self, observations: tuple[SeriesObservation, ...]) -> None:
        self.selected_table.setRowCount(len(observations))
        for row, point in enumerate(observations, start=1):
            values = (
                str(row),
                point.observed_on.isoformat(),
                point.published_on.isoformat() if point.published_on else tr("empty"),
                f"{point.annual_fraction * 100:f}",
                point.kind.value,
            )
            for column, value in enumerate(values):
                self.selected_table.setItem(row - 1, column, QTableWidgetItem(value))

    def show_error(self, message: str) -> None:
        self.message.setText(message)
        self.selected_table.setRowCount(0)
        self.run_button.setEnabled(self.series_combo.count() > 0)

    def _delete(self) -> None:
        digest = self.series_combo.currentData()
        if isinstance(digest, str):
            self.delete_requested.emit(digest)

    def _run(self) -> None:
        digest = self.series_combo.currentData()
        if isinstance(digest, str):
            self.run_requested.emit(digest, self.start_date.text())
