"""Offscreen graph and exact-month table for hypothetical step paths."""

from decimal import Decimal

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from loansim.analysis.stress import RateControl
from loansim.gui.rate_path_editor import RatePathEditor


def _monthly_rates(editor: RatePathEditor) -> tuple[str, ...]:
    values = []
    for row in range(editor.monthly_table.rowCount()):
        item = editor.monthly_table.item(row, 1)
        assert item is not None
        values.append(item.text())
    return tuple(values)


def test_editor_shows_stepwise_months_and_exact_cell_edit() -> None:
    app = QApplication.instance() or QApplication([])
    editor = RatePathEditor()
    editor.set_path(
        first_period=1,
        last_period=4,
        controls=(RateControl(1, Decimal("0.05")), RateControl(3, Decimal("0.09"))),
    )

    assert _monthly_rates(editor) == ("0.05", "0.05", "0.09", "0.09")
    second = editor.monthly_table.item(1, 1)
    assert second is not None
    second.setText("0.07")
    app.processEvents()

    assert editor.controls() == (
        RateControl(1, Decimal("0.05")),
        RateControl(2, Decimal("0.07")),
        RateControl(3, Decimal("0.09")),
    )
    assert _monthly_rates(editor) == ("0.05", "0.07", "0.09", "0.09")
    editor.close()


def test_dragging_graph_control_changes_month_without_interpolation() -> None:
    app = QApplication.instance() or QApplication([])
    editor = RatePathEditor()
    editor.set_path(
        first_period=1,
        last_period=4,
        controls=(RateControl(1, Decimal("0.05")), RateControl(3, Decimal("0.09"))),
    )
    editor.show()
    app.processEvents()
    start = editor.canvas.point_position(1)
    end = QPoint(editor.canvas.month_x(4), start.y())
    QTest.mousePress(editor.canvas, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(editor.canvas, end)
    QTest.mouseRelease(editor.canvas, Qt.MouseButton.LeftButton, pos=end)
    app.processEvents()

    assert editor.controls()[1].period == 4
    assert _monthly_rates(editor) == ("0.05", "0.05", "0.05", "0.09")
    editor.close()


def test_first_graph_control_stays_at_first_shockable_month() -> None:
    app = QApplication.instance() or QApplication([])
    editor = RatePathEditor()
    editor.set_path(
        first_period=1,
        last_period=4,
        controls=(RateControl(1, Decimal("0.05")), RateControl(3, Decimal("0.09"))),
    )
    editor.show()
    app.processEvents()
    start = editor.canvas.point_position(0)
    end = QPoint(editor.canvas.month_x(2), start.y())
    QTest.mousePress(editor.canvas, Qt.MouseButton.LeftButton, pos=start)
    QTest.mouseMove(editor.canvas, end)
    QTest.mouseRelease(editor.canvas, Qt.MouseButton.LeftButton, pos=end)
    app.processEvents()

    assert editor.controls()[0] == RateControl(1, Decimal("0.05"))
    assert _monthly_rates(editor) == ("0.05", "0.05", "0.09", "0.09")
    editor.close()
