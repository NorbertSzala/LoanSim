"""Offscreen explicit search controls and numeric Pareto alternatives."""

from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from threading import Event

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from loansim.analysis.optimization import SearchConstraints, SearchSpace, search_candidates
from loansim.core.rates import FixedRate
from loansim.data.codec import ScenarioSnapshot
from loansim.gui.optimization_view import OptimizationView
from test_data_codec import sample_snapshot


def _until(app: QCoreApplication, condition: Callable[[], bool]) -> None:
    for _ in range(500):
        app.processEvents()
        if condition():
            return
        QTest.qWait(10)
    raise AssertionError("optimization worker did not finish")


def test_view_discloses_combination_count_and_emits_explicit_axes() -> None:
    app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    view = OptimizationView()
    view.set_scenario(
        snapshot,
        "Example",
        (("Current", snapshot.rate_plan), ("Zero", FixedRate(Decimal("0")))),
    )
    view.down_payments_input.setText("250;500")
    view.terms_input.setText("1;2")
    view.extras_input.setText("0;100")
    second_plan = view.rate_list.item(1)
    assert second_plan is not None
    second_plan.setSelected(True)
    requests: list[tuple[SearchSpace, SearchConstraints]] = []
    view.run_requested.connect(lambda space, limits: requests.append((space, limits)))

    assert "16" in view.combination_count.text()
    view.run_button.click()

    assert len(requests) == 1
    assert requests[0][0].down_payments == (Decimal("250.00"), Decimal("500.00"))
    assert len(requests[0][0].rate_plans) == 2
    assert requests[0][0].monthly_extras == (Decimal("0.00"), Decimal("100.00"))
    view.close()
    app.processEvents()


def test_view_rejects_1001_explicit_combinations_before_search() -> None:
    app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    view = OptimizationView()
    view.set_scenario(snapshot, "Example", (("Current", snapshot.rate_plan),))
    requests: list[tuple[SearchSpace, SearchConstraints]] = []
    view.run_requested.connect(lambda space, limits: requests.append((space, limits)))

    view.down_payments_input.setText(";".join(str(value) for value in range(1001)))

    assert "1001" in view.combination_count.text()
    assert not view.run_button.isEnabled()
    view.run_button.click()
    assert requests == []
    view.close()
    app.processEvents()


def test_view_shows_pareto_and_infeasible_reason_in_numeric_table() -> None:
    app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    view = OptimizationView()
    view.set_scenario(snapshot, "Example", (("Zero", FixedRate(Decimal("0"))),))
    result = search_candidates(
        snapshot,
        SearchSpace(
            down_payments=(Decimal("250.00"),),
            term_months=(2,),
            installment_types=(snapshot.terms.installment_type,),
            rate_plans=(FixedRate(Decimal("0")),),
            monthly_extras=(Decimal("0.00"),),
        ),
        SearchConstraints(max_initial_cash=Decimal("200.00")),
    )
    view.set_result(result)

    assert view.results_table.rowCount() == 1
    status = view.results_table.item(0, 11)
    assert status is not None and "N/D" in status.text()
    assert "initial cash" in status.toolTip()
    view.close()
    app.processEvents()


def test_window_runs_explicit_search_in_worker(tmp_path: Path) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    window = create_window(tmp_path / "history.sqlite3")
    snapshot = sample_snapshot()
    window.current_snapshot = snapshot
    window.result_view.set_result(snapshot.result)
    window.result_view.optimization_button.click()
    _until(app, lambda: window.optimization_view.run_button.isEnabled())
    window.optimization_view.run_button.click()
    _until(app, lambda: window.optimization_view.results_table.rowCount() == 1)

    assert window.tabs.currentWidget() is window.optimization_view
    table = window.optimization_view.results_table
    cost = table.item(0, 6)
    cash = table.item(0, 7)
    mandatory = table.item(0, 8)
    status = table.item(0, 11)
    assert cost is not None and cost.text() == "15.02"
    assert cash is not None and cash.text() == "250.00"
    assert mandatory is not None and mandatory.text() == "507.51"
    assert status is not None and "Front Pareto" in status.text()
    window.close()
    app.processEvents()


def test_financial_form_change_cannot_reenable_old_search(tmp_path: Path) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    window = create_window(tmp_path / "history.sqlite3")
    snapshot = sample_snapshot()
    window.current_snapshot = snapshot
    window.result_view.set_result(snapshot.result)
    window.result_view.optimization_button.click()
    _until(app, lambda: window.optimization_view.run_button.isEnabled())

    window._form_changed()
    window.optimization_view.terms_input.setText("3")

    assert window.current_snapshot is None
    assert not window.optimization_view.run_button.isEnabled()
    assert window.optimization_view.results_table.rowCount() == 0
    window._validation_timer.stop()
    window._dirty = False
    window.close()
    app.processEvents()


def test_late_search_result_is_discarded_after_axis_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import loansim.gui.main_window as main_window

    app = QApplication.instance() or QApplication([])
    window = main_window.create_window(tmp_path / "history.sqlite3")
    snapshot = sample_snapshot()
    window.current_snapshot = snapshot
    window.result_view.set_result(snapshot.result)
    window.result_view.optimization_button.click()
    _until(app, lambda: window.optimization_view.run_button.isEnabled())
    started = Event()
    release = Event()

    def delayed_search(
        scenario: ScenarioSnapshot, space: SearchSpace, limits: SearchConstraints
    ) -> object:
        started.set()
        if not release.wait(5):
            raise TimeoutError("search worker was not released")
        return search_candidates(scenario, space, limits)

    monkeypatch.setattr(main_window, "search_candidates", delayed_search)
    window.optimization_view.run_button.click()
    _until(app, started.is_set)
    window.optimization_view.terms_input.setText("3")
    release.set()
    _until(app, lambda: not window._tasks)

    assert window.optimization_view.results_table.rowCount() == 0
    assert window.optimization_view.run_button.isEnabled()
    window.close()
    app.processEvents()
