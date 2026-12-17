"""Small-window access to existing desktop workflows."""

from pathlib import Path

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QScrollArea

from loansim.gui.historical_view import HistoricalView
from loansim.gui.main_window import LoanSimWindow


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
