"""Local template list and actions; application logic lives in the main window."""

from PySide6.QtCore import Qt, Signal, SignalInstance
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from loansim.data.repository import TemplateSummary
from loansim.gui.strings import tr


class TemplateView(QWidget):
    apply_requested = Signal(str)
    rename_requested = Signal(str)
    delete_requested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        intro = QLabel(tr("template_intro"))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        self.templates = QListWidget()
        self.templates.setObjectName("scenario_templates")
        self.empty_label = QLabel(tr("templates_empty"))
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label)
        layout.addWidget(self.templates)
        buttons = QVBoxLayout()
        self.apply_button = QPushButton(tr("template_apply"))
        self.rename_button = QPushButton(tr("template_rename"))
        self.delete_button = QPushButton(tr("template_delete"))
        buttons.addWidget(self.apply_button)
        secondary_actions = QHBoxLayout()
        secondary_actions.addWidget(self.rename_button)
        secondary_actions.addWidget(self.delete_button)
        buttons.addLayout(secondary_actions)
        layout.addLayout(buttons)
        self.apply_button.clicked.connect(lambda: self._request(self.apply_requested))
        self.rename_button.clicked.connect(lambda: self._request(self.rename_requested))
        self.delete_button.clicked.connect(lambda: self._request(self.delete_requested))

    def _request(self, signal: SignalInstance) -> None:
        current = self.templates.currentItem()
        if current is not None:
            identifier = current.data(Qt.ItemDataRole.UserRole)
            if isinstance(identifier, str):
                signal.emit(identifier)

    def set_templates(self, templates: tuple[TemplateSummary, ...]) -> None:
        current = self.templates.currentItem()
        previous_id = current.data(Qt.ItemDataRole.UserRole) if current is not None else None
        self.templates.clear()
        for template in templates:
            item = QListWidgetItem(template.name)
            item.setData(Qt.ItemDataRole.UserRole, template.id)
            item.setToolTip(
                template.name + "\n" + tr("template_tooltip", created=template.created_at)
            )
            self.templates.addItem(item)
            if template.id == previous_id:
                self.templates.setCurrentItem(item)
        self.empty_label.setVisible(not templates)
