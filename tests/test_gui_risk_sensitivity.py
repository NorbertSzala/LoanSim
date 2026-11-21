"""Offscreen risk map selection and worker result."""

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from threading import Event

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from loansim.gui.risk_stress_view import RiskGridRequest, RiskStressView
from test_analysis_break_even import _pair


def _until(app: QCoreApplication, condition: Callable[[], bool]) -> None:
    for _ in range(500):
        app.processEvents()
        if condition():
            return
        QTest.qWait(10)
    raise AssertionError("risk map worker did not finish")


def test_risk_view_uses_two_explicit_rate_controls_and_numeric_grid() -> None:
    app = QApplication.instance() or QApplication([])
    _fixed, variable = _pair()
    view = RiskStressView()
    view.set_scenario(variable.snapshot, "Variable")
    view.income_input.setText("1000")
    view.rate_toggle.setChecked(True)
    view.first_axis_input.setText("0.03;0.06")
    view.second_axis_input.setText("0.06;0.12")
    requests: list[RiskGridRequest] = []
    view.sensitivity_requested.connect(lambda request: requests.append(request))
    view.sensitivity_button.click()
    assert len(requests) == 1
    assert requests[0].first_values == (Decimal("0.03"), Decimal("0.06"))
    view.close()
    app.processEvents()


def test_window_runs_risk_grid_in_worker(tmp_path: Path) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    _fixed, variable = _pair()
    window = create_window(tmp_path / "history.sqlite3")
    window.current_snapshot = variable.snapshot
    window.result_view.set_result(variable.snapshot.result)
    window.result_view.risk_button.click()
    view = window.risk_stress_view
    view.income_input.setText("1000")
    view.rate_toggle.setChecked(True)
    view.first_axis_input.setText("0.03;0.06")
    view.second_axis_input.setText("0.06;0.12")
    view.sensitivity_button.click()
    _until(app, lambda: view.sensitivity_table.rowCount() == 2)
    first_cell = view.sensitivity_table.item(0, 0)
    second_cell = view.sensitivity_table.item(0, 1)
    last_cell = view.sensitivity_table.item(1, 1)
    assert first_cell is not None and first_cell.text() == "603.00 (m. 1)"
    assert second_cell is not None and second_cell.text() == "606.00 (m. 2)"
    assert last_cell is not None and last_cell.text() == "606.00 (m. 1)"
    window.close()
    app.processEvents()


def test_financial_form_change_cannot_reenable_old_risk_grid(tmp_path: Path) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    _fixed, variable = _pair()
    window = create_window(tmp_path / "history.sqlite3")
    window.current_snapshot = variable.snapshot
    window.result_view.set_result(variable.snapshot.result)
    window.result_view.risk_button.click()
    view = window.risk_stress_view
    view.rate_toggle.setChecked(True)
    assert view.sensitivity_button.isEnabled()

    window._form_changed()
    view.first_axis_input.setText("0.03;0.05")

    assert window.current_snapshot is None
    assert not view.run_button.isEnabled()
    assert not view.sensitivity_button.isEnabled()
    window._validation_timer.stop()
    window._dirty = False
    window.close()
    app.processEvents()


def test_late_risk_grid_is_discarded_after_axis_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import loansim.gui.main_window as main_window
    from loansim.analysis.risk import HouseholdInputs
    from loansim.analysis.risk_sensitivity import evaluate_risk_sensitivity
    from loansim.analysis.stress import RateControl, StressAdjustments
    from loansim.data.codec import ScenarioSnapshot

    app = QApplication.instance() or QApplication([])
    _fixed, variable = _pair()
    window = main_window.create_window(tmp_path / "history.sqlite3")
    window.current_snapshot = variable.snapshot
    window.result_view.set_result(variable.snapshot.result)
    window.result_view.risk_button.click()
    view = window.risk_stress_view
    view.rate_toggle.setChecked(True)
    view.first_axis_input.setText("0.03;0.06")
    view.second_axis_input.setText("0.06;0.12")
    started = Event()
    release = Event()

    def delayed_grid(
        snapshot: ScenarioSnapshot,
        household: HouseholdInputs,
        adjustments: StressAdjustments,
        *,
        controls: tuple[RateControl, ...],
        first_index: int,
        second_index: int,
        first_values: tuple[Decimal, ...],
        second_values: tuple[Decimal, ...],
    ) -> object:
        started.set()
        if not release.wait(5):
            raise TimeoutError("risk grid worker was not released")
        return evaluate_risk_sensitivity(
            snapshot,
            household,
            adjustments,
            controls=controls,
            first_index=first_index,
            second_index=second_index,
            first_values=first_values,
            second_values=second_values,
        )

    monkeypatch.setattr(main_window, "evaluate_risk_sensitivity", delayed_grid)
    view.sensitivity_button.click()
    _until(app, started.is_set)
    view.first_axis_input.setText("0.03;0.07")
    release.set()
    _until(app, lambda: not window._tasks)

    assert view.sensitivity_table.rowCount() == 0
    assert view.sensitivity_button.isEnabled()
    window.close()
    app.processEvents()
