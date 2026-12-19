"""Small-window access to existing desktop workflows."""

from pathlib import Path
from typing import cast

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QScrollArea, QWidget

from loansim.gui.historical_view import HistoricalView
from loansim.gui.main_window import LoanSimWindow
from loansim.gui.template_view import TemplateView


def test_results_remain_reachable_at_800_by_600(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    window = LoanSimWindow(tmp_path / "history.sqlite3")
    window.resize(800, 600)
    window.show()
    app.processEvents()

    assert window.width() <= 800
    assert window.height() <= 600
    for index in range(window.tabs.count()):
        window.tabs.setCurrentIndex(index)
        app.processEvents()
        assert window.width() <= 800, window.tabs.tabText(index)
    window.tabs.setCurrentWidget(window.history)
    app.processEvents()
    for button in (
        window.history.open_button,
        window.history.duplicate_button,
        window.history.delete_button,
        window.history.compare_button,
        window.history.sensitivity_button,
        window.history.time_value_button,
        window.history.create_template_button,
    ):
        position = button.mapTo(window, QPoint(0, 0))
        assert button.isVisibleTo(window)
        assert 0 <= position.x() and position.x() + button.width() <= window.width()
        assert 0 <= position.y() and position.y() + button.height() <= window.height()
    window.tabs.setCurrentIndex(1)
    app.processEvents()
    results_page = window.tabs.widget(1)
    assert isinstance(results_page, QScrollArea)
    assert results_page.verticalScrollBar().maximum() > 0
    window.result_view.details_button.click()
    app.processEvents()
    assert window.width() <= 800
    assert window.result_view.schedule.isVisibleTo(window)
    results_page.ensureWidgetVisible(window.result_view.schedule)
    assert results_page.verticalScrollBar().value() > 0
    window.close()


def test_historical_rate_header_keeps_its_percent_unit_readable() -> None:
    app = QApplication.instance() or QApplication([])
    view = HistoricalView()
    view.resize(800, 600)
    view.show()
    app.processEvents()

    header = view.selected_table.horizontalHeader()
    label = view.selected_table.horizontalHeaderItem(3)
    assert label is not None
    assert header.sectionSize(3) >= header.fontMetrics().horizontalAdvance(label.text()) + 12
    view.close()


def test_truncated_tabs_expose_full_names_in_tooltips(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    window = LoanSimWindow(tmp_path / "history.sqlite3")
    window.resize(800, 600)
    window.show()
    app.processEvents()

    assert all(
        window.tabs.tabToolTip(index) == window.tabs.tabText(index)
        for index in range(window.tabs.count())
    )
    window.close()


def test_large_text_keeps_eleven_destinations_reachable_at_800_by_600(tmp_path: Path) -> None:
    app = cast(QApplication, QApplication.instance() or QApplication([]))
    original_font = app.font()
    large_font = app.font()
    large_font.setPointSizeF(large_font.pointSizeF() * 2.2)
    app.setFont(large_font)
    window = None
    try:
        window = LoanSimWindow(tmp_path / "history.sqlite3")
        window.resize(800, 600)
        window.show()
        app.processEvents()
        max_page_width = max(
            cast(QWidget, window.tabs.widget(i)).minimumSizeHint().width()
            for i in range(window.tabs.count())
        )
        max_page_height = max(
            cast(QWidget, window.tabs.widget(i)).minimumSizeHint().height()
            for i in range(window.tabs.count())
        )
        assert window.tabs.minimumSizeHint().width() <= max_page_width + 12
        assert window.tabs.minimumSizeHint().height() <= max_page_height + 12
        assert window.width() <= 800
        assert window.height() <= 600
        for index in range(window.tabs.count()):
            window.tabs.setCurrentIndex(index)
            app.processEvents()
            assert window.width() <= 800, window.tabs.tabText(index)
            assert window.navigation.item_for_index(index).text(0) == window.tabs.tabText(index)
        window.resize(1100, 800)
        app.processEvents()
        assert window.navigation.isVisibleTo(window)
        tree = window.navigation.tree
        for index in range(window.tabs.count()):
            item = window.navigation.item_for_index(index)
            width = tree.fontMetrics().horizontalAdvance(item.text(0))
            assert tree.visualItemRect(item).left() + width + 8 <= tree.viewport().width()
    finally:
        if window is not None:
            window.close()
        app.setFont(original_font)


def test_template_actions_fit_with_enlarged_text() -> None:
    app = cast(QApplication, QApplication.instance() or QApplication([]))
    original_font = app.font()
    large_font = app.font()
    large_font.setPointSizeF(large_font.pointSizeF() * 2.2)
    app.setFont(large_font)
    view = None
    try:
        view = TemplateView()
        view.resize(620, 500)
        view.show()
        app.processEvents()
        assert view.width() <= 620
        for button in (view.apply_button, view.rename_button, view.delete_button):
            assert button.isVisibleTo(view)
            assert button.x() + button.width() <= view.width()
    finally:
        if view is not None:
            view.close()
        app.setFont(original_font)
