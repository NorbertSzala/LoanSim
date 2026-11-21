"""Offscreen selected-scenario risk table and explicit trade-off labels."""

from collections.abc import Callable
from pathlib import Path
from threading import Event

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from loansim.analysis.comparison import project_scenario
from loansim.data.repository import SavedScenario
from test_analysis_risk_comparison import _risk_pair


def _until(app: QCoreApplication, condition: Callable[[], bool]) -> None:
    for _ in range(500):
        app.processEvents()
        if condition():
            return
        QTest.qWait(10)
    raise AssertionError("risk comparison worker did not finish")


def test_comparison_risk_table_shows_conflicting_best_indicators(tmp_path: Path) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    fast, slow = _risk_pair()
    window = create_window(tmp_path / "history.sqlite3")
    view = window.comparison_view
    view.set_comparison((fast, slow), (project_scenario(fast), project_scenario(slow)))
    view.risk_income_input.setText("2000")
    view.risk_expenses_input.setText("500")
    view.risk_reserves_input.setText("2000")
    view.risk_budget_input.setText("600")
    view.risk_comparison_button.click()
    _until(app, lambda: view.risk_table.rowCount() == 2)

    first = view.risk_table.item(0, 0)
    second = view.risk_table.item(1, 0)
    fast_mandatory = view.risk_table.item(0, 1)
    slow_mandatory = view.risk_table.item(1, 1)
    fast_budget = view.risk_table.item(0, 3)
    slow_budget = view.risk_table.item(1, 3)
    assert first is not None and "Fast" in first.text()
    assert second is not None and "Slow" in second.text()
    assert fast_mandatory is not None and fast_mandatory.text() == "500.00 (m. 1)"
    assert slow_mandatory is not None and slow_mandatory.text() == "507.51 (m. 1)"
    assert fast_budget is not None and fast_budget.text() == "400.00 (m. 1)"
    assert slow_budget is not None and slow_budget.text() == "0.00 (m. 1)"
    assert "Najniższe maks. obowiązkowe obciążenie: Fast" in view.risk_best.text()
    assert "Najmniejsze maks. przekroczenie limitu: Slow" in view.risk_best.text()
    assert "Różne" in view.risk_tradeoff.text()
    window.close()
    app.processEvents()


def test_late_risk_comparison_is_discarded_after_household_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import loansim.gui.main_window as main_window
    from loansim.analysis.risk import HouseholdInputs
    from loansim.analysis.risk_comparison import compare_risk

    app = QApplication.instance() or QApplication([])
    fast, slow = _risk_pair()
    window = main_window.create_window(tmp_path / "history.sqlite3")
    view = window.comparison_view
    view.set_comparison((fast, slow), (project_scenario(fast), project_scenario(slow)))
    view.risk_income_input.setText("2000")
    started = Event()
    release = Event()

    def delayed_comparison(
        scenarios: tuple[SavedScenario, ...], household: HouseholdInputs
    ) -> object:
        started.set()
        if not release.wait(5):
            raise TimeoutError("risk comparison worker was not released")
        return compare_risk(scenarios, household)

    monkeypatch.setattr(main_window, "compare_risk", delayed_comparison)
    view.risk_comparison_button.click()
    _until(app, started.is_set)
    view.risk_income_input.setText("1000")
    release.set()
    _until(app, lambda: not window._tasks)

    assert view.risk_table.rowCount() == 0
    assert view.risk_comparison_button.isEnabled()
    window.close()
    app.processEvents()
