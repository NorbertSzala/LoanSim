"""Offscreen fixed/variable grid controls and crossing disclosure."""

from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from threading import Event

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from loansim.analysis.break_even import BreakEvenGrid
from loansim.analysis.comparison import project_scenario
from loansim.analysis.stress import RateControl
from loansim.core.amortization import simulate
from loansim.core.rates import FixedRate
from loansim.data.repository import SavedScenario, ScenarioRepository, ScenarioSummary
from loansim.gui.break_even_view import BreakEvenRequest, BreakEvenView
from test_analysis_break_even import _pair


def _until(app: QCoreApplication, condition: Callable[[], bool]) -> None:
    for _ in range(500):
        app.processEvents()
        if condition():
            return
        QTest.qWait(10)
    raise AssertionError("break-even worker did not finish")


def test_grid_discloses_exact_equality_and_slice_intervals() -> None:
    from loansim.analysis.break_even import evaluate_break_even_grid

    app = QApplication.instance() or QApplication([])
    fixed, variable = _pair()
    view = BreakEvenView()
    view.set_pair(fixed, variable)
    view.first_axis_input.setText("0.03;0.06")
    view.second_axis_input.setText("0.06;0.12")
    requests: list[BreakEvenRequest] = []
    view.run_requested.connect(lambda options: requests.append(options))
    view.run_button.click()
    assert len(requests) == 1
    options = requests[0]
    grid = evaluate_break_even_grid(
        fixed,
        variable,
        controls=options.controls,
        first_index=options.first_index,
        second_index=options.second_index,
        first_values=options.first_values,
        second_values=options.second_values,
        near_tolerance=options.near_tolerance,
    )
    view.set_grid(grid)
    assert view.grid_table.rowCount() == 2
    assert view.grid_table.columnCount() == 2
    equality = view.grid_table.item(0, 1)
    assert equality is not None and "Równość" in equality.text()
    assert "[0.12, 0.12]" in view.crossings_label.text()
    view.close()
    app.processEvents()


def test_view_lists_every_crossing_from_a_grid_slice() -> None:
    from loansim.analysis.break_even import BreakEvenCell, BreakEvenGrid

    app = QApplication.instance() or QApplication([])
    fixed, variable = _pair()
    view = BreakEvenView()
    view.set_pair(fixed, variable)
    axis = tuple(Decimal(value) for value in ("0.01", "0.02", "0.03", "0.04"))
    differences = tuple(Decimal(value) for value in ("-1", "1", "-1", "1"))
    cells = tuple(
        BreakEvenCell(
            Decimal("0.03"), value, difference, "variable" if difference < 0 else "fixed", None
        )
        for value, difference in zip(axis, differences, strict=True)
    )
    view.set_grid(BreakEvenGrid((Decimal("0.03"),), axis, (cells,), Decimal("9.00")))

    for interval in ("[0.01, 0.02]", "[0.02, 0.03]", "[0.03, 0.04]"):
        assert interval in view.crossings_label.text()
    view.close()
    app.processEvents()


def test_near_needs_explicit_tolerance_and_no_crossing_is_reported() -> None:
    from loansim.analysis.break_even import evaluate_break_even_grid

    app = QApplication.instance() or QApplication([])
    fixed, variable = _pair()
    view = BreakEvenView()
    view.set_pair(fixed, variable)
    view.first_axis_input.setText("0.03;0.04")
    view.second_axis_input.setText("0.06")
    view.tolerance_input.setText("0.10")
    captured: list[BreakEvenRequest] = []
    view.run_requested.connect(lambda options: captured.append(options))
    view.run_button.click()
    options = captured[0]
    assert options.near_tolerance == Decimal("0.10")
    view.set_grid(
        evaluate_break_even_grid(
            fixed,
            variable,
            controls=options.controls,
            first_index=options.first_index,
            second_index=options.second_index,
            first_values=options.first_values,
            second_values=options.second_values,
            near_tolerance=options.near_tolerance,
        )
    )
    assert "Brak" in view.crossings_label.text()
    view.close()
    app.processEvents()


def test_comparison_opens_break_even_and_runs_worker(tmp_path: Path) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    fixed, variable = _pair()
    window = create_window(tmp_path / "history.sqlite3")
    window.comparison_view.set_comparison(
        (fixed, variable), (project_scenario(fixed), project_scenario(variable))
    )
    assert window.comparison_view.break_even_button.isEnabled()
    window.comparison_view.break_even_button.click()
    assert window.tabs.currentWidget() is window.break_even_view
    window.break_even_view.first_axis_input.setText("0.03;0.06")
    window.break_even_view.second_axis_input.setText("0.06;0.12")
    window.break_even_view.run_button.click()
    _until(app, lambda: window.break_even_view.grid_table.rowCount() == 2)
    first = window.break_even_view.grid_table.item(0, 0)
    equal = window.break_even_view.grid_table.item(0, 1)
    last = window.break_even_view.grid_table.item(1, 1)
    assert first is not None and "Zmienna -3.00" in first.text()
    assert equal is not None and "Równość +0.00" in equal.text()
    assert last is not None and "Stała +3.00" in last.text()
    assert "[0.12, 0.12]" in window.break_even_view.crossings_label.text()
    window.close()
    app.processEvents()


def test_comparison_disables_break_even_for_incomparable_principal() -> None:
    from loansim.gui.comparison_view import ComparisonView

    app = QApplication.instance() or QApplication([])
    fixed, variable = _pair()
    changed_terms = replace(variable.snapshot.terms, purchase_loan=Decimal("1000.00"))
    changed_snapshot = replace(
        variable.snapshot,
        terms=changed_terms,
        result=simulate(
            changed_terms,
            variable.snapshot.rate_plan,
            variable.snapshot.overpayments,
        ),
    )
    changed_variable = replace(variable, snapshot=changed_snapshot)
    view = ComparisonView()
    view.set_comparison(
        (fixed, changed_variable),
        (project_scenario(fixed), project_scenario(changed_variable)),
    )

    assert not view.break_even_button.isEnabled()
    assert "N/D" in view.break_even_hint.text()
    assert "kwota" in view.break_even_hint.text().lower()
    view.close()
    app.processEvents()


def test_late_break_even_grid_is_discarded_after_axis_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import loansim.gui.main_window as main_window
    from loansim.analysis.break_even import evaluate_break_even_grid
    from loansim.analysis.stress import RateControl

    app = QApplication.instance() or QApplication([])
    fixed, variable = _pair()
    window = main_window.create_window(tmp_path / "history.sqlite3")
    window.comparison_view.set_comparison(
        (fixed, variable), (project_scenario(fixed), project_scenario(variable))
    )
    window.comparison_view.break_even_button.click()
    view = window.break_even_view
    view.first_axis_input.setText("0.03;0.06")
    view.second_axis_input.setText("0.06;0.12")
    started = Event()
    release = Event()

    def delayed_grid(
        fixed_scenario: SavedScenario,
        variable_scenario: SavedScenario,
        *,
        controls: tuple[RateControl, ...],
        first_index: int,
        second_index: int,
        first_values: tuple[Decimal, ...],
        second_values: tuple[Decimal, ...],
        near_tolerance: Decimal | None,
    ) -> object:
        started.set()
        if not release.wait(5):
            raise TimeoutError("break-even worker was not released")
        return evaluate_break_even_grid(
            fixed_scenario,
            variable_scenario,
            controls=controls,
            first_index=first_index,
            second_index=second_index,
            first_values=first_values,
            second_values=second_values,
            near_tolerance=near_tolerance,
        )

    monkeypatch.setattr(main_window, "evaluate_break_even_grid", delayed_grid)
    view.run_button.click()
    _until(app, started.is_set)
    view.second_axis_input.setText("0.06;0.15")
    release.set()
    _until(app, lambda: not window._tasks)

    assert view.grid_table.rowCount() == 0
    assert view.run_button.isEnabled()
    window.close()
    app.processEvents()


def test_saved_rate_change_invalidates_open_break_even_and_pending_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import loansim.gui.main_window as main_window
    from loansim.analysis.break_even import BreakEvenGrid, evaluate_break_even_grid
    from loansim.analysis.stress import RateControl

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    fixed_source, variable_source = _pair()
    fixed = repo.save("Fixed", "#112233", "", fixed_source.snapshot)
    variable = repo.save("Variable", "#112233", "", variable_source.snapshot)
    window = main_window.create_window(db)
    window._compare((fixed.id, variable.id))
    _until(app, lambda: window.comparison_view.break_even_button.isEnabled())
    window.comparison_view.break_even_button.click()
    view = window.break_even_view
    view.first_axis_input.setText("0.03;0.06")
    view.second_axis_input.setText("0.06;0.12")
    view.run_button.click()
    _until(app, lambda: view.grid_table.rowCount() == 2)
    assert view._grid is not None and view._grid.fixed_cost == Decimal("9.00")

    started = Event()
    release = Event()

    def delayed_grid(
        fixed_scenario: SavedScenario,
        variable_scenario: SavedScenario,
        *,
        controls: tuple[RateControl, ...],
        first_index: int,
        second_index: int,
        first_values: tuple[Decimal, ...],
        second_values: tuple[Decimal, ...],
        near_tolerance: Decimal | None,
    ) -> BreakEvenGrid:
        started.set()
        if not release.wait(5):
            raise TimeoutError("break-even worker was not released")
        return evaluate_break_even_grid(
            fixed_scenario,
            variable_scenario,
            controls=controls,
            first_index=first_index,
            second_index=second_index,
            first_values=first_values,
            second_values=second_values,
            near_tolerance=near_tolerance,
        )

    monkeypatch.setattr(main_window, "evaluate_break_even_grid", delayed_grid)
    view.run_button.click()
    _until(app, started.is_set)
    updated_rate = FixedRate(Decimal("0.12"))
    repo.save(
        "Fixed",
        "#112233",
        "",
        replace(
            fixed.snapshot,
            rate_plan=updated_rate,
            result=simulate(fixed.snapshot.terms, updated_rate, fixed.snapshot.overpayments),
        ),
        scenario_id=fixed.id,
        save_kind="recalculated",
    )
    window._refresh_history()
    assert view.grid_table.rowCount() == 0
    _until(
        app,
        lambda: (
            window.comparison_view._records[fixed.id].snapshot.result.financing_cost
            == Decimal("18.00")
        ),
    )
    rows_after_refresh = view.grid_table.rowCount()
    assert not view.run_button.isEnabled()
    release.set()
    _until(app, lambda: not window._tasks)
    assert rows_after_refresh == 0
    assert view.grid_table.rowCount() == 0
    assert not view.run_button.isEnabled()
    assert window._break_even_pair is None

    window.tabs.setCurrentWidget(window.comparison_view)
    window.comparison_view.break_even_button.click()
    view.first_axis_input.setText("0.03;0.06")
    view.second_axis_input.setText("0.06;0.12")
    monkeypatch.setattr(main_window, "evaluate_break_even_grid", evaluate_break_even_grid)
    view.run_button.click()
    _until(app, lambda: view.grid_table.rowCount() == 2)
    assert view._grid is not None and view._grid.fixed_cost == Decimal("18.00")
    first = view.grid_table.item(0, 0)
    assert first is not None and "Zmienna -12.00" in first.text()
    window.close()
    app.processEvents()


def test_unchanged_history_refresh_preserves_break_even_draft_and_grid(tmp_path: Path) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    fixed_source, variable_source = _pair()
    fixed = repo.save("Fixed", "#112233", "", fixed_source.snapshot)
    variable = repo.save("Variable", "#112233", "", variable_source.snapshot)
    window = create_window(db)
    window._compare((fixed.id, variable.id))
    _until(app, lambda: window.comparison_view.break_even_button.isEnabled())
    window.comparison_view.break_even_button.click()
    view = window.break_even_view
    view.first_axis_input.setText("0.031;0.06")
    view.second_axis_input.setText("0.06;0.12")
    view.tolerance_input.setText("0.10")
    view.run_button.click()
    _until(app, lambda: view.grid_table.rowCount() == 2)

    window._refresh_history()
    _until(app, lambda: not window._tasks)

    assert view.grid_table.rowCount() == 2
    assert view.run_button.isEnabled()
    assert view.first_axis_input.text() == "0.031;0.06"
    assert view.second_axis_input.text() == "0.06;0.12"
    assert view.tolerance_input.text() == "0.10"
    assert window._break_even_pair == (fixed, variable)
    window.close()
    app.processEvents()


def test_overlapping_unchanged_history_refreshes_restore_break_even_grid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    fixed_source, variable_source = _pair()
    fixed = repo.save("Fixed", "#112233", "", fixed_source.snapshot)
    variable = repo.save("Variable", "#112233", "", variable_source.snapshot)
    window = create_window(db)
    window._compare((fixed.id, variable.id))
    _until(app, lambda: window.comparison_view.break_even_button.isEnabled())
    _until(app, lambda: not window._tasks)
    window.comparison_view.break_even_button.click()
    view = window.break_even_view
    view.first_axis_input.setText("0.03;0.06")
    view.second_axis_input.setText("0.06;0.12")
    view.run_button.click()
    _until(app, lambda: view.grid_table.rowCount() == 2)

    original_list = ScenarioRepository.list_scenarios
    first_started = Event()
    first_release = Event()
    calls = 0

    def delayed_list(self: ScenarioRepository) -> tuple[ScenarioSummary, ...]:
        nonlocal calls
        calls += 1
        if calls == 1:
            first_started.set()
            if not first_release.wait(5):
                raise TimeoutError("first history load was not released")
        return original_list(self)

    monkeypatch.setattr(ScenarioRepository, "list_scenarios", delayed_list)
    window._refresh_history()
    _until(app, first_started.is_set)
    window._refresh_history()
    try:
        _until(app, lambda: len(window._tasks) == 1)
        assert view.grid_table.rowCount() == 2
        assert view.run_button.isEnabled()
    finally:
        first_release.set()
        _until(app, lambda: not window._tasks)
        window.close()
        app.processEvents()


def test_changed_history_blocks_worker_result_while_refresh_is_loading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import loansim.gui.main_window as main_window
    from loansim.analysis.break_even import evaluate_break_even_grid

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    fixed_source, variable_source = _pair()
    fixed = repo.save("Fixed", "#112233", "", fixed_source.snapshot)
    variable = repo.save("Variable", "#112233", "", variable_source.snapshot)
    window = main_window.create_window(db)
    window._compare((fixed.id, variable.id))
    _until(app, lambda: window.comparison_view.break_even_button.isEnabled())
    window.comparison_view.break_even_button.click()
    view = window.break_even_view
    view.first_axis_input.setText("0.03;0.06")
    view.second_axis_input.setText("0.06;0.12")
    worker_started = Event()
    worker_release = Event()
    load_started = Event()
    load_release = Event()

    def delayed_grid(
        fixed_scenario: SavedScenario,
        variable_scenario: SavedScenario,
        *,
        controls: tuple[RateControl, ...],
        first_index: int,
        second_index: int,
        first_values: tuple[Decimal, ...],
        second_values: tuple[Decimal, ...],
        near_tolerance: Decimal | None,
    ) -> BreakEvenGrid:
        worker_started.set()
        if not worker_release.wait(5):
            raise TimeoutError("break-even worker was not released")
        return evaluate_break_even_grid(
            fixed_scenario,
            variable_scenario,
            controls=controls,
            first_index=first_index,
            second_index=second_index,
            first_values=first_values,
            second_values=second_values,
            near_tolerance=near_tolerance,
        )

    original_list = ScenarioRepository.list_scenarios

    def delayed_list(self: ScenarioRepository) -> tuple[ScenarioSummary, ...]:
        load_started.set()
        if not load_release.wait(5):
            raise TimeoutError("history loader was not released")
        return original_list(self)

    monkeypatch.setattr(main_window, "evaluate_break_even_grid", delayed_grid)
    view.run_button.click()
    _until(app, worker_started.is_set)
    updated_rate = FixedRate(Decimal("0.12"))
    repo.save(
        "Fixed",
        "#112233",
        "",
        replace(
            fixed.snapshot,
            rate_plan=updated_rate,
            result=simulate(fixed.snapshot.terms, updated_rate, fixed.snapshot.overpayments),
        ),
        scenario_id=fixed.id,
        save_kind="recalculated",
    )
    monkeypatch.setattr(ScenarioRepository, "list_scenarios", delayed_list)
    window._refresh_history()
    _until(app, load_started.is_set)
    worker_release.set()
    _until(app, lambda: len(window._tasks) == 1)
    try:
        assert view.grid_table.rowCount() == 0
    finally:
        load_release.set()
        _until(app, lambda: not window._tasks)
        window.close()
        app.processEvents()
    assert window._break_even_pair is None


def test_failed_history_refresh_restores_current_break_even_grid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    fixed_source, variable_source = _pair()
    fixed = repo.save("Fixed", "#112233", "", fixed_source.snapshot)
    variable = repo.save("Variable", "#112233", "", variable_source.snapshot)
    window = create_window(db)
    window._compare((fixed.id, variable.id))
    _until(app, lambda: window.comparison_view.break_even_button.isEnabled())
    window.comparison_view.break_even_button.click()
    view = window.break_even_view
    view.first_axis_input.setText("0.03;0.06")
    view.second_axis_input.setText("0.06;0.12")
    view.run_button.click()
    _until(app, lambda: view.grid_table.rowCount() == 2)

    def unavailable(_repo: ScenarioRepository) -> tuple[ScenarioSummary, ...]:
        raise RuntimeError("history unavailable")

    monkeypatch.setattr(ScenarioRepository, "list_scenarios", unavailable)
    window._refresh_history()
    _until(app, lambda: not window._tasks)

    assert view.grid_table.rowCount() == 2
    assert view.run_button.isEnabled()
    assert window._break_even_pair == (fixed, variable)
    window.close()
    app.processEvents()
