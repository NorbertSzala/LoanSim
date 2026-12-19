"""Grouped desktop navigation preserves existing page and form identities."""

from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from loansim.data.repository import ScenarioSummary, TemplateSummary
from loansim.gui.history_view import HistoryView
from loansim.gui.main_window import LoanSimWindow
from loansim.gui.template_view import TemplateView


def test_grouped_navigation_reaches_all_existing_pages(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    window = LoanSimWindow(tmp_path / "history.sqlite3")
    window.show()
    app.processEvents()

    assert not window.tabs.tabBar().isVisibleTo(window)
    assert window.navigation.isVisibleTo(window)
    assert window.navigation.geometry().right() < window.tabs.geometry().left()
    assert [window.navigation.item_for_index(i).text(0) for i in range(11)] == [
        "Symulacja",
        "Wyniki",
        "Historia",
        "Szablony",
        "Dane historyczne",
        "Porównanie",
        "Wrażliwość",
        "Wartość pieniądza",
        "Ryzyko i stres",
        "Optymalizacja",
        "Próg opłacalności",
    ]
    for index in range(window.tabs.count()):
        item = window.navigation.item_for_index(index)
        window.navigation.tree.scrollToItem(item)
        app.processEvents()
        rect = window.navigation.tree.visualItemRect(item)
        QTest.mouseClick(
            window.navigation.tree.viewport(), Qt.MouseButton.LeftButton, pos=rect.center()
        )
        assert window.tabs.currentIndex() == index
        assert window.navigation.tree.currentItem() is item
    window.close()


def test_keyboard_navigation_and_programmatic_page_changes_stay_in_sync(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    window = LoanSimWindow(tmp_path / "history.sqlite3")
    window.show()
    app.processEvents()

    tree = window.navigation.tree
    tree.setFocus()
    tree.setCurrentItem(window.navigation.item_for_index(0))
    QTest.keyClick(tree, Qt.Key.Key_Down)
    assert window.tabs.currentWidget() is window.result_view
    window.tabs.setCurrentWidget(window.time_value_view)
    assert tree.currentItem() is window.navigation.item_for_index(7)
    assert tree.hasFocus()
    window.close()


def test_arrow_keys_can_visit_every_navigation_destination(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    window = LoanSimWindow(tmp_path / "history.sqlite3")
    window.show()
    app.processEvents()
    tree = window.navigation.tree
    tree.setFocus()
    tree.setCurrentItem(window.navigation.item_for_index(0))
    visited = {0}
    for _ in range(16):
        QTest.keyClick(tree, Qt.Key.Key_Down)
        current = tree.currentItem()
        if current is not None:
            index = current.data(0, Qt.ItemDataRole.UserRole)
            if isinstance(index, int):
                visited.add(index)
    assert visited == set(range(11))
    window.close()


def test_page_navigation_keeps_unsaved_form_inputs(tmp_path: Path) -> None:
    QApplication.instance() or QApplication([])
    window = LoanSimWindow(tmp_path / "history.sqlite3")
    window.form.fields["price"].setText("987654.32")
    window.navigation.open_index(2)
    window.navigation.open_index(0)
    assert window.form.fields["price"].text() == "987654.32"
    window._dirty = False
    window.close()


def test_compact_navigation_menu_has_keyboard_route_to_advanced_view(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    window = LoanSimWindow(tmp_path / "history.sqlite3")
    window.resize(800, 600)
    window.show()
    app.processEvents()

    button = window.compact_navigation
    assert button.isVisibleTo(window)
    menu = button.menu()
    assert menu is not None
    action = next(item for item in menu.actions() if item.text() == "Wartość pieniądza")
    button.setFocus()
    menu.popup(button.mapToGlobal(QPoint(0, button.height())))
    app.processEvents()
    menu.setActiveAction(action)
    QTest.keyClick(menu, Qt.Key.Key_Return)
    assert window.tabs.currentWidget() is window.time_value_view
    assert window.navigation.tree.currentItem() is window.navigation.item_for_index(7)
    window.close()


def test_tab_from_compact_menu_reaches_current_page(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    window = LoanSimWindow(tmp_path / "history.sqlite3")
    window.resize(800, 600)
    window.show()
    app.processEvents()
    window.compact_navigation.setFocus()

    QTest.keyClick(window.compact_navigation, Qt.Key.Key_Tab)
    app.processEvents()

    focused = QApplication.focusWidget()
    assert focused is not None
    assert window.tabs.isAncestorOf(focused)
    window.close()


def test_empty_and_dense_saved_lists_keep_full_names_available() -> None:
    app = QApplication.instance() or QApplication([])
    history = HistoryView()
    templates = TemplateView()
    history.resize(600, 500)
    templates.resize(600, 500)
    history.show()
    templates.show()
    app.processEvents()
    assert history.empty_label.isVisibleTo(history)
    assert templates.empty_label.isVisibleTo(templates)

    name = "Żółta Łódź — mieszkanie rodzinne z długą nazwą i nadpłatami " * 2
    scenarios = tuple(
        ScenarioSummary(str(i), name if i == 0 else f"Wariant {i}", "#3355AA", "now", "now")
        for i in range(1001)
    )
    saved_templates = tuple(
        TemplateSummary(str(i), name if i == 0 else f"Szablon {i}", "now", "now")
        for i in range(1001)
    )
    history.set_scenarios(scenarios)
    templates.set_templates(saved_templates)
    app.processEvents()
    assert history.scenarios.count() == 1001
    assert templates.templates.count() == 1001
    assert not history.empty_label.isVisibleTo(history)
    assert not templates.empty_label.isVisibleTo(templates)
    assert name in history.scenarios.item(0).toolTip()
    assert name in templates.templates.item(0).toolTip()
    assert history.width() <= 600
    assert templates.width() <= 600
    history.close()
    templates.close()
