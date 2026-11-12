"""Offscreen sensitivity heatmap and explicit hypothetical inputs."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from threading import Event

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QWidget

from loansim.analysis.sensitivity import SensitivityCell, SensitivityGrid, evaluate_sensitivity
from loansim.core.amortization import simulate
from loansim.core.models import OverpaymentPlan
from loansim.data.codec import ScenarioSnapshot
from loansim.data.repository import SavedScenario, ScenarioRepository
from test_data_codec import sample_snapshot


def _dispose(widget: QWidget) -> None:
    widget.close()
    widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app = QApplication.instance()
    if app is not None:
        app.processEvents()


def test_sensitivity_view_shows_all_metrics_and_infeasible_reason() -> None:
    # Catches a heatmap that renders an impossible cell as zero or omits its cause.
    from loansim.gui.sensitivity_view import SensitivityView

    _app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    record = SavedScenario("id", "Example", "#3355AA", "", "", "", "0.1.0", snapshot)
    view = SensitivityView()
    view.set_scenario(record)
    assert "bieżącym silnikiem" in view.scenario_label.text()
    view.rates_input.setText("0; 0.12")
    view.extras_input.setText("0; 503")
    requests: list[tuple[tuple[Decimal, ...], tuple[Decimal, ...]]] = []
    view.run_requested.connect(lambda rates, extras: requests.append((rates, extras)))
    view.run_button.click()
    assert requests == [((Decimal("0"), Decimal("0.12")), (Decimal("0"), Decimal("503")))]

    view.set_grid(
        evaluate_sensitivity(snapshot, rates=requests[0][0], monthly_extras=requests[0][1])
    )
    assert view.heatmap.rowCount() == 2
    assert view.heatmap.columnCount() == 2
    item = view.heatmap.item(1, 1)
    assert item is not None and item.text() == "10.00"
    view.metric_selector.setCurrentIndex(view.metric_selector.findData("months"))
    item = view.heatmap.item(1, 1)
    assert item is not None and item.text() == "1"
    _dispose(view)


def test_recomputed_grid_clears_details_from_previous_cell() -> None:
    # A newly computed map must not describe a cell from the previous map.
    from loansim.gui.sensitivity_view import SensitivityView

    _app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    view = SensitivityView()
    view.set_grid(
        evaluate_sensitivity(snapshot, rates=(Decimal("0.12"),), monthly_extras=(Decimal("0"),))
    )
    view._show_details(0, 0)
    assert "15.02 PLN" in view.details.text()

    view.set_grid(
        evaluate_sensitivity(snapshot, rates=(Decimal("0"),), monthly_extras=(Decimal("503"),))
    )

    item = view.heatmap.item(0, 0)
    assert item is not None and item.text() == "0.00"
    assert view.details.text() == ""
    _dispose(view)


def test_editing_sensitivity_axes_clears_previous_grid() -> None:
    # A changed hypothesis must not leave the old result beside the new inputs.
    from loansim.gui.sensitivity_view import SensitivityView

    _app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    view = SensitivityView()
    view.rates_input.setText("0.12")
    view.extras_input.setText("0")
    view.set_grid(
        evaluate_sensitivity(snapshot, rates=(Decimal("0.12"),), monthly_extras=(Decimal("0"),))
    )
    view._show_details(0, 0)
    item = view.heatmap.item(0, 0)
    assert item is not None and item.text() == "15.02"

    view.rates_input.setText("0")

    assert view.heatmap.rowCount() == 0
    assert view.details.text() == ""
    _dispose(view)


def test_inflight_sensitivity_result_is_discarded_after_axis_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A worker response for 12% must not appear after the user changes the input to 0%.
    from PySide6.QtTest import QTest

    import loansim.gui.main_window as main_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    saved = ScenarioRepository(db).save("Example", "#3355AA", "", sample_snapshot())
    window = main_window.create_window(db_path=db)
    window._show_sensitivity(saved.id)
    for _ in range(500):
        app.processEvents()
        if window._sensitivity_record is not None and not window._tasks:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("sensitivity scenario did not load")

    started = Event()
    release = Event()

    def delayed(
        snapshot: ScenarioSnapshot,
        *,
        rates: tuple[Decimal, ...],
        monthly_extras: tuple[Decimal, ...],
    ) -> SensitivityGrid:
        started.set()
        if not release.wait(5):
            raise TimeoutError("sensitivity test worker was not released")
        return evaluate_sensitivity(snapshot, rates=rates, monthly_extras=monthly_extras)

    monkeypatch.setattr(main_window, "evaluate_sensitivity", delayed)
    window.sensitivity_view.rates_input.setText("0.12")
    window.sensitivity_view.extras_input.setText("0")
    window.sensitivity_view.run_button.click()
    for _ in range(500):
        app.processEvents()
        if started.is_set():
            break
        QTest.qWait(10)
    else:
        raise AssertionError("sensitivity worker did not start")

    window.sensitivity_view.rates_input.setText("0")
    release.set()
    for _ in range(500):
        app.processEvents()
        if not window._tasks:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("sensitivity worker did not finish")

    assert window.sensitivity_view.heatmap.rowCount() == 0
    assert window.sensitivity_view.run_button.isEnabled()
    _dispose(window)


def test_window_runs_sensitivity_for_selected_saved_scenario(tmp_path: Path) -> None:
    # Catches an unconnected heatmap or computation on stale scenario inputs.
    from PySide6.QtTest import QTest

    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    ScenarioRepository(db).save("Example", "#3355AA", "", sample_snapshot())
    window = create_window(db_path=db)
    for _ in range(500):
        app.processEvents()
        if window.history.scenarios.count() == 1 and not window._tasks:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("history did not load")
    window.history.scenarios.setCurrentRow(0)
    window.history.sensitivity_button.click()
    for _ in range(500):
        app.processEvents()
        if window.tabs.currentWidget() is window.sensitivity_view:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("sensitivity scenario did not load")
    window.sensitivity_view.rates_input.setText("0; 0.12")
    window.sensitivity_view.extras_input.setText("0; 503")
    window.sensitivity_view.run_button.click()
    for _ in range(500):
        app.processEvents()
        if window.sensitivity_view.heatmap.rowCount() == 2:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("sensitivity grid did not load")
    item = window.sensitivity_view.heatmap.item(1, 1)
    assert item is not None and item.text() == "10.00"
    _dispose(window)


def test_infeasible_heatmap_cell_has_polish_reason() -> None:
    # Catches a gray N/D cell whose explanation is inaccessible or untranslated.
    from loansim.gui.sensitivity_view import SensitivityView

    _app = QApplication.instance() or QApplication([])
    original = sample_snapshot()
    plan = OverpaymentPlan(monthly_cap=Decimal("510.00"))
    base = replace(
        original,
        overpayments=plan,
        result=simulate(original.terms, original.rate_plan, plan),
    )
    grid = evaluate_sensitivity(
        base,
        rates=(Decimal("0.50"),),
        monthly_extras=(Decimal("0.00"),),
    )
    view = SensitivityView()
    view.set_grid(grid)

    item = view.heatmap.item(0, 0)
    assert item is not None and item.text() == "N/D"
    assert "limit" in item.toolTip().lower()
    assert "monthly cap" not in item.toolTip().lower()
    _dispose(view)


def test_numeric_overflow_cell_has_short_rate_label_and_polish_reason() -> None:
    from loansim.gui.sensitivity_view import SensitivityView

    _app = QApplication.instance() or QApplication([])
    grid = evaluate_sensitivity(
        sample_snapshot(),
        rates=(Decimal("0.12"), Decimal("1e100000")),
        monthly_extras=(Decimal("0"),),
    )
    view = SensitivityView()
    view.set_grid(grid)

    item = view.heatmap.item(1, 0)
    header = view.heatmap.verticalHeaderItem(1)
    assert item is not None and item.text() == "N/D"
    assert "zakres" in item.toolTip().lower()
    assert "numeric range" not in item.toolTip().lower()
    assert header is not None and len(header.text()) < 40 and "%" in header.text()
    _dispose(view)


def test_scientific_rate_header_stays_short_for_long_mantissa() -> None:
    from loansim.gui.sensitivity_view import SensitivityView

    _app = QApplication.instance() or QApplication([])
    rate = Decimal("1." + "1234567890" * 100 + "E+100000")
    cell = SensitivityCell(rate, Decimal("0"), None, None, None, "numeric range exceeded")
    grid = SensitivityGrid((rate,), (Decimal("0"),), ((cell,),))
    view = SensitivityView()
    view.set_grid(grid)

    header = view.heatmap.verticalHeaderItem(0)
    assert header is not None and format(rate, "E") in header.toolTip()
    assert len(header.text()) < 40
    assert "E+" in header.text() and header.text().endswith("%")
    _dispose(view)


def test_sensitivity_selection_refreshes_after_scenario_edit(tmp_path: Path) -> None:
    # Catches a grid run against an old snapshot after history reports a saved edit.
    from dataclasses import replace

    from PySide6.QtTest import QTest

    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    saved = repo.save("Example", "#3355AA", "", sample_snapshot())
    window = create_window(db_path=db)
    window._show_sensitivity(saved.id)
    for _ in range(500):
        app.processEvents()
        if window.tabs.currentWidget() is window.sensitivity_view and not window._tasks:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("sensitivity scenario did not load")

    old = sample_snapshot()
    terms = replace(
        old.terms,
        purchase_loan=Decimal("2000.00"),
        property_price=Decimal("2250.00"),
    )
    updated = replace(old, terms=terms, result=simulate(terms, old.rate_plan, old.overpayments))
    repo.save(
        "Example",
        "#3355AA",
        "",
        updated,
        scenario_id=saved.id,
        save_kind="recalculated",
    )
    window._refresh_history()
    for _ in range(500):
        app.processEvents()
        current = window._sensitivity_record
        if current is not None and current.snapshot.terms.purchase_loan == Decimal("2000.00"):
            break
        QTest.qWait(10)
    else:
        raise AssertionError("sensitivity input remained stale")
    window.sensitivity_view.rates_input.setText("0.12")
    window.sensitivity_view.extras_input.setText("0")
    window.sensitivity_view.run_button.click()
    for _ in range(500):
        app.processEvents()
        if window.sensitivity_view.heatmap.rowCount() == 1:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("sensitivity grid did not load")
    item = window.sensitivity_view.heatmap.item(0, 0)
    assert item is not None and item.text() == "30.05"
    repo.delete(saved.id)
    window._refresh_history()
    for _ in range(500):
        app.processEvents()
        if (
            window._sensitivity_record is None
            and not window.sensitivity_view.run_button.isEnabled()
        ):
            break
        QTest.qWait(10)
    else:
        raise AssertionError("deleted scenario remains available for sensitivity")
    _dispose(window)
