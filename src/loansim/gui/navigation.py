"""Text-first navigation for the existing desktop destinations."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QLabel,
    QSizePolicy,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from loansim.gui.strings import tr

NAVIGATION_GROUPS = (
    ("nav_group_main", (0, 1)),
    ("nav_group_scenarios", (2, 3, 5)),
    ("nav_group_data", (4,)),
    ("nav_group_analysis", (6, 7, 8, 9, 10)),
)

_DESTINATIONS = (
    "tab_simulation",
    "tab_results",
    "tab_history",
    "tab_templates",
    "tab_historical",
    "tab_comparison",
    "tab_sensitivity",
    "tab_time_value",
    "tab_risk",
    "tab_optimization",
    "tab_break_even",
)


class NavigationPane(QWidget):
    """Keep every destination visible by name and operable with Qt's tree keys."""

    open_requested = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("navigation_pane")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.setMinimumWidth(0)
        self.setMaximumWidth(350)
        layout = QVBoxLayout(self)
        heading = QLabel(tr("nav_heading"))
        heading_font = QFont(heading.font())
        heading_font.setBold(True)
        heading.setFont(heading_font)
        layout.addWidget(heading)
        self.tree = QTreeWidget()
        self.tree.setObjectName("navigation_tree")
        self.tree.setAccessibleName(tr("nav_heading"))
        self.tree.setHeaderHidden(True)
        self.tree.setIndentation(12)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._items: dict[int, QTreeWidgetItem] = {}
        for group_key, indexes in NAVIGATION_GROUPS:
            group = QTreeWidgetItem((tr(group_key),))
            group.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.tree.addTopLevelItem(group)
            for index in indexes:
                label = tr(_DESTINATIONS[index])
                item = QTreeWidgetItem((label,))
                item.setData(0, Qt.ItemDataRole.UserRole, index)
                item.setToolTip(0, label)
                group.addChild(item)
                self._items[index] = item
            group.setExpanded(True)
        self.tree.currentItemChanged.connect(self._selection_changed)
        layout.addWidget(self.tree)
        self.select_index(0)

    def item_for_index(self, index: int) -> QTreeWidgetItem:
        return self._items[index]

    def preferred_width(self) -> int:
        label_width = max(
            self.tree.fontMetrics().horizontalAdvance(item.text(0)) for item in self._items.values()
        )
        return max(190, label_width + 72)

    def open_index(self, index: int) -> None:
        item = self.item_for_index(index)
        parent = item.parent()
        if parent is not None:
            parent.setExpanded(True)
        self.tree.setCurrentItem(item)

    def select_index(self, index: int) -> None:
        item = self.item_for_index(index)
        parent = item.parent()
        if parent is not None:
            parent.setExpanded(True)
        self.tree.blockSignals(True)
        self.tree.setCurrentItem(item)
        self.tree.blockSignals(False)

    def _selection_changed(
        self, current: QTreeWidgetItem | None, _previous: QTreeWidgetItem | None
    ) -> None:
        if current is None:
            return
        index = current.data(0, Qt.ItemDataRole.UserRole)
        if isinstance(index, int):
            self.open_requested.emit(index)
