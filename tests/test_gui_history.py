"""History refresh keeps selection and unsaved metadata drafts."""

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from loansim.data.repository import ScenarioSummary
from loansim.gui.history_view import HistoryView


def test_refresh_keeps_selected_scenarios_and_metadata_drafts() -> None:
    app = QApplication.instance() or QApplication([])
    view = HistoryView()
    scenarios = (
        ScenarioSummary("first", "First", "#112233", "created", "modified"),
        ScenarioSummary("second", "Second", "#112233", "created", "modified"),
    )
    view.set_scenarios(scenarios)
    view.scenarios.setCurrentRow(0)
    view.scenarios.item(1).setSelected(True)
    view.group_name.setText("unsaved group")
    view.labels_input.setText("unsaved label")

    view.set_scenarios(scenarios)

    assert {item.data(Qt.ItemDataRole.UserRole) for item in view.scenarios.selectedItems()} == {
        "first",
        "second",
    }
    assert view.scenarios.currentItem().data(Qt.ItemDataRole.UserRole) == "first"
    assert view.group_name.text() == "unsaved group"
    assert view.labels_input.text() == "unsaved label"
    assert view.compare_button.isEnabled()
    view.close()
    app.processEvents()


def test_refresh_updates_saved_metadata_when_there_is_no_draft() -> None:
    app = QApplication.instance() or QApplication([])
    view = HistoryView()
    original = ScenarioSummary(
        "first", "First", "#112233", "created", "modified", group_name="Old", labels=("One",)
    )
    view.set_scenarios((original,))
    view.scenarios.setCurrentRow(0)
    assert view.group_name.text() == "Old"
    assert view.labels_input.text() == "One"

    view.set_scenarios((replace(original, group_name="New", labels=("Two",)),))

    assert view.group_name.text() == "New"
    assert view.labels_input.text() == "Two"
    view.close()
    app.processEvents()
