"""Explicit controls for opening, copying, and deleting saved scenarios."""

from PySide6.QtCore import QItemSelectionModel, Qt, Signal, SignalInstance
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from loansim.data.repository import ComparisonSet, ScenarioSummary
from loansim.gui.strings import tr


class HistoryView(QScrollArea):
    open_requested = Signal(str)
    duplicate_requested = Signal(str)
    delete_requested = Signal(str)
    compare_requested = Signal(tuple)
    group_requested = Signal(str, str)
    labels_requested = Signal(str, tuple)
    open_set_requested = Signal(str)
    delete_set_requested = Signal(str)
    sensitivity_requested = Signal(str)
    time_value_requested = Signal(str)
    create_template_requested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._all_scenarios: tuple[ScenarioSummary, ...] = ()
        content = QWidget()
        layout = QVBoxLayout(content)
        self.group_filter = QComboBox()
        self.group_filter.setObjectName("history_group_filter")
        self.group_filter.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.group_filter.setMinimumContentsLength(12)
        self.group_filter.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.group_filter.addItem(tr("group_all"), None)
        layout.addWidget(self.group_filter)
        self.label_filter = QComboBox()
        self.label_filter.setObjectName("history_label_filter")
        self.label_filter.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.label_filter.setMinimumContentsLength(12)
        self.label_filter.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.label_filter.addItem(tr("label_all"), None)
        layout.addWidget(self.label_filter)
        self.scenarios = QListWidget()
        self.scenarios.setObjectName("scenario_history")
        self.scenarios.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.empty_label = QLabel(tr("history_empty"))
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label)
        layout.addWidget(self.scenarios)
        primary_buttons = QVBoxLayout()
        self.open_button = QPushButton(tr("open"))
        self.duplicate_button = QPushButton(tr("duplicate"))
        self.delete_button = QPushButton(tr("delete"))
        self.compare_button = QPushButton(tr("compare"))
        self.compare_button.setEnabled(False)
        self.sensitivity_button = QPushButton(tr("sensitivity_open"))
        self.time_value_button = QPushButton(tr("time_value_open"))
        self.create_template_button = QPushButton(tr("template_create"))
        primary_buttons.addWidget(self.open_button)
        primary_buttons.addWidget(self.duplicate_button)
        primary_buttons.addWidget(self.delete_button)
        primary_buttons.addWidget(self.compare_button)
        layout.addLayout(primary_buttons)
        analysis_buttons = QVBoxLayout()
        analysis_buttons.addWidget(self.sensitivity_button)
        analysis_buttons.addWidget(self.time_value_button)
        analysis_buttons.addWidget(self.create_template_button)
        layout.addLayout(analysis_buttons)
        groups = QVBoxLayout()
        self.group_name = QLineEdit()
        self.group_name.setPlaceholderText(tr("group_placeholder"))
        self.set_group_button = QPushButton(tr("group_assign"))
        groups.addWidget(self.group_name)
        groups.addWidget(self.set_group_button)
        layout.addLayout(groups)
        labels = QVBoxLayout()
        self.labels_input = QLineEdit()
        self.labels_input.setPlaceholderText(tr("labels_placeholder"))
        self.set_labels_button = QPushButton(tr("labels_assign"))
        labels.addWidget(self.labels_input)
        labels.addWidget(self.set_labels_button)
        layout.addLayout(labels)
        set_controls = QVBoxLayout()
        self.comparison_sets = QComboBox()
        self.comparison_sets.setObjectName("comparison_sets")
        self.comparison_sets.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.comparison_sets.setMinimumContentsLength(12)
        self.comparison_sets.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.open_set_button = QPushButton(tr("comparison_open_set"))
        self.delete_set_button = QPushButton(tr("comparison_delete_set"))
        set_controls.addWidget(self.comparison_sets)
        set_controls.addWidget(self.open_set_button)
        set_controls.addWidget(self.delete_set_button)
        layout.addLayout(set_controls)
        self.setWidgetResizable(True)
        self.setWidget(content)
        self.open_button.clicked.connect(lambda: self._request(self.open_requested))
        self.duplicate_button.clicked.connect(lambda: self._request(self.duplicate_requested))
        self.delete_button.clicked.connect(lambda: self._request(self.delete_requested))
        self.compare_button.clicked.connect(self._compare)
        self.sensitivity_button.clicked.connect(lambda: self._request(self.sensitivity_requested))
        self.time_value_button.clicked.connect(lambda: self._request(self.time_value_requested))
        self.create_template_button.clicked.connect(
            lambda: self._request(self.create_template_requested)
        )
        self.set_group_button.clicked.connect(self._set_group)
        self.set_labels_button.clicked.connect(self._set_labels)
        self.group_filter.currentIndexChanged.connect(self._render)
        self.label_filter.currentIndexChanged.connect(self._render)
        self.scenarios.itemSelectionChanged.connect(self._selection_changed)
        self.open_set_button.clicked.connect(lambda: self._request_set(self.open_set_requested))
        self.delete_set_button.clicked.connect(lambda: self._request_set(self.delete_set_requested))

    def _request_set(self, signal: SignalInstance) -> None:
        identifier = self.comparison_sets.currentData()
        if isinstance(identifier, str):
            signal.emit(identifier)

    def set_comparison_sets(self, sets: tuple[ComparisonSet, ...]) -> None:
        previous = self.comparison_sets.currentData()
        self.comparison_sets.clear()
        for item in sets:
            self.comparison_sets.addItem(item.name, item.id)
        index = self.comparison_sets.findData(previous)
        if index >= 0:
            self.comparison_sets.setCurrentIndex(index)
        enabled = bool(sets)
        self.open_set_button.setEnabled(enabled)
        self.delete_set_button.setEnabled(enabled)

    def _selection_changed(self) -> None:
        self.compare_button.setEnabled(len(self.scenarios.selectedItems()) >= 2)
        selected = self.scenarios.currentItem()
        if selected is not None:
            identifier = selected.data(Qt.ItemDataRole.UserRole)
            scenario = next((item for item in self._all_scenarios if item.id == identifier), None)
            if scenario is not None:
                self.group_name.setText(scenario.group_name)
                self.labels_input.setText(", ".join(scenario.labels))

    def _compare(self) -> None:
        selected = self.scenarios.selectedItems()
        if len(selected) >= 2:
            self.compare_requested.emit(
                tuple(item.data(Qt.ItemDataRole.UserRole) for item in selected)
            )

    def _set_group(self) -> None:
        selected = self.scenarios.currentItem()
        if selected is not None:
            self.group_requested.emit(
                selected.data(Qt.ItemDataRole.UserRole), self.group_name.text()
            )

    def _set_labels(self) -> None:
        selected = self.scenarios.currentItem()
        if selected is not None:
            self.labels_requested.emit(
                selected.data(Qt.ItemDataRole.UserRole),
                tuple(part.strip() for part in self.labels_input.text().split(",") if part.strip()),
            )

    def _request(self, signal: SignalInstance) -> None:
        selected = self.scenarios.currentItem()
        if selected is not None:
            signal.emit(selected.data(Qt.ItemDataRole.UserRole))

    def set_scenarios(self, scenarios: tuple[ScenarioSummary, ...]) -> None:
        current = self.scenarios.currentItem()
        current_id = current.data(Qt.ItemDataRole.UserRole) if current is not None else None
        previous_current = next(
            (item for item in self._all_scenarios if item.id == current_id), None
        )
        group_is_draft = (
            previous_current is not None and self.group_name.text() != previous_current.group_name
        )
        labels_is_draft = previous_current is not None and self.labels_input.text() != ", ".join(
            previous_current.labels
        )
        self._all_scenarios = scenarios
        previous = self.group_filter.currentData()
        previous_label = self.label_filter.currentData()
        groups = sorted({item.group_name for item in scenarios if item.group_name})
        self.group_filter.blockSignals(True)
        self.group_filter.clear()
        self.group_filter.addItem(tr("group_all"), None)
        self.group_filter.addItem(tr("group_ungrouped"), "")
        for group in groups:
            self.group_filter.addItem(group, group)
        index = self.group_filter.findData(previous)
        self.group_filter.setCurrentIndex(index if index >= 0 else 0)
        self.group_filter.blockSignals(False)
        labels = sorted({label for item in scenarios for label in item.labels})
        self.label_filter.blockSignals(True)
        self.label_filter.clear()
        self.label_filter.addItem(tr("label_all"), None)
        for label in labels:
            self.label_filter.addItem(label, label)
        index = self.label_filter.findData(previous_label)
        self.label_filter.setCurrentIndex(index if index >= 0 else 0)
        self.label_filter.blockSignals(False)
        self._render()
        updated_current = next((item for item in scenarios if item.id == current_id), None)
        if updated_current is not None and self.scenarios.currentItem() is not None:
            if not group_is_draft:
                self.group_name.setText(updated_current.group_name)
            if not labels_is_draft:
                self.labels_input.setText(", ".join(updated_current.labels))

    def _render(self, *_args: object) -> None:
        selected_ids = {
            item.data(Qt.ItemDataRole.UserRole) for item in self.scenarios.selectedItems()
        }
        current = self.scenarios.currentItem()
        current_id = current.data(Qt.ItemDataRole.UserRole) if current is not None else None
        group_draft = self.group_name.text()
        labels_draft = self.labels_input.text()
        self.scenarios.blockSignals(True)
        self.scenarios.clear()
        selected_group = self.group_filter.currentData()
        selected_label = self.label_filter.currentData()
        current_item = None
        for scenario in self._all_scenarios:
            if selected_group is not None and scenario.group_name != selected_group:
                continue
            if selected_label is not None and selected_label not in scenario.labels:
                continue
            item = QListWidgetItem(
                tr("history_item", name=scenario.name, modified_at=scenario.modified_at)
                + (" [" + ", ".join(scenario.labels) + "]" if scenario.labels else "")
            )
            item.setData(Qt.ItemDataRole.UserRole, scenario.id)
            item.setToolTip(
                scenario.name
                + "\n"
                + tr("history_tooltip", id=scenario.id, created_at=scenario.created_at)
            )
            self.scenarios.addItem(item)
            if scenario.id == current_id:
                current_item = item
            if scenario.id in selected_ids:
                item.setSelected(True)
        if current_item is not None:
            self.scenarios.setCurrentItem(current_item, QItemSelectionModel.SelectionFlag.NoUpdate)
        self.scenarios.blockSignals(False)
        self.empty_label.setText(
            tr("history_empty" if not self._all_scenarios else "history_no_matches")
        )
        self.empty_label.setVisible(self.scenarios.count() == 0)
        self.compare_button.setEnabled(len(self.scenarios.selectedItems()) >= 2)
        self.group_name.setText(group_draft)
        self.labels_input.setText(labels_draft)
