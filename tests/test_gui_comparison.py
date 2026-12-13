"""Offscreen comparison chart contracts with a numeric alternative."""

from collections.abc import Callable
from dataclasses import replace
from datetime import date
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, Qt
from PySide6.QtWidgets import QApplication, QTableWidget, QWidget

from loansim.analysis.comparison import ScenarioProjection, project_scenario
from loansim.core.amortization import simulate
from loansim.core.rates import FixedRate
from loansim.data.repository import SavedScenario, ScenarioRepository, ScenarioSummary
from loansim.gui.main_window import LoanSimWindow, create_window
from test_data_codec import sample_snapshot


def _dispose(widget: QWidget) -> None:
    widget.close()
    widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app = QApplication.instance()
    if app is not None:
        app.processEvents()


def _projection(identifier: str, name: str) -> ScenarioProjection:
    snapshot = sample_snapshot()
    return project_scenario(
        SavedScenario(identifier, name, "#3355AA", "", "", "", "0.1.0", snapshot)
    )


def test_comparison_ranking_names_lowest_modeled_cost_only_for_matching_baselines() -> None:
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    base = sample_snapshot()
    zero_rate = FixedRate(Decimal("0"))
    cheaper = replace(
        base,
        rate_plan=zero_rate,
        result=simulate(base.terms, zero_rate, base.overpayments),
    )
    fixed = SavedScenario("fixed", "Fixed", "#112233", "", "", "", "0.1.0", base)
    low = SavedScenario("low", "Cheaper", "#112233", "", "", "", "0.1.0", cheaper)
    view = ComparisonView()
    view.set_comparison((fixed, low), (project_scenario(fixed), project_scenario(low)))

    assert "Cheaper" in view.cost_ranking.text()
    assert "koszt finansowania" in view.cost_ranking.text()

    other_terms = replace(
        base.terms, property_price=Decimal("1150.00"), purchase_loan=Decimal("900.00")
    )
    other = replace(
        low,
        snapshot=replace(
            cheaper,
            terms=other_terms,
            result=simulate(other_terms, zero_rate, base.overpayments),
        ),
    )
    view.set_comparison((fixed, other), (project_scenario(fixed), project_scenario(other)))
    assert "N/D" in view.cost_ranking.text()
    _dispose(view)


def _cell_text(table: QTableWidget, row: int, column: int) -> str:
    item = table.item(row, column)
    assert item is not None
    return item.text()


def _deferred_window(
    db: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[LoanSimWindow, list[tuple[Callable[[], object], Callable[[Any], None]]]]:
    """Keep real Qt and SQLite behavior while controlling worker completion order."""
    queued: list[tuple[Callable[[], object], Callable[[Any], None]]] = []

    def defer(
        _window: LoanSimWindow,
        operation: Callable[[], object],
        on_success: Callable[[Any], None],
        _on_failure: Callable[[str], None] | None = None,
    ) -> None:
        queued.append((operation, on_success))

    monkeypatch.setattr(LoanSimWindow, "_run", defer)
    window = create_window(db_path=db)
    assert len(queued) == 3
    # Independent template and CSV-version loads are not part of history ordering.
    template_load, template_ready = queued.pop(1)
    template_ready(template_load())
    rate_load, rate_ready = queued.pop(1)
    rate_ready(rate_load())
    return window, queued


def test_older_history_response_cannot_replace_newer_scenarios(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    window, queued = _deferred_window(db, monkeypatch)

    window._refresh_history()
    old_result = queued[1][0]()
    repo.set_group(first.id, "Updated group")
    window._refresh_history()
    queued[2][1](queued[2][0]())
    queued[1][1](old_result)

    assert window.history.group_filter.findData("Updated group") >= 0
    _dispose(window)


def test_last_requested_named_set_wins_when_loads_finish_out_of_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    second = repo.save("Second", "#AA5533", "", sample_snapshot())
    older = repo.save_comparison_set("Older", (first.id, second.id))
    latest = repo.save_comparison_set(
        "Latest", (second.id, first.id), metric="cumulative_interest", axis="date"
    )
    window, queued = _deferred_window(db, monkeypatch)

    window._open_comparison_set(older.id)
    window._open_comparison_set(latest.id)
    queued[2][1](queued[2][0]())
    queued[1][1](queued[1][0]())
    for operation, on_success in queued[3:]:
        on_success(operation())

    view = window.comparison_view
    assert view.set_name.text() == "Latest"
    assert view.metric_selector.currentData() == "cumulative_interest"
    assert view.axis.currentData() == "date"
    assert _cell_text(view.summary, 0, 0) == "Second"
    _dispose(window)


def test_new_selection_supersedes_pending_named_set_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    second = repo.save("Second", "#AA5533", "", sample_snapshot())
    saved = repo.save_comparison_set("Saved", (first.id, second.id))
    window, queued = _deferred_window(db, monkeypatch)

    window._open_comparison_set(saved.id)
    window._compare((second.id, first.id))
    queued[1][1](queued[1][0]())
    for operation, on_success in queued[2:]:
        on_success(operation())

    view = window.comparison_view
    assert view.set_name.text() == ""
    assert _cell_text(view.summary, 0, 0) == "Second"
    _dispose(window)


def test_pending_comparison_reloads_after_scenario_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    second = repo.save("Second", "#AA5533", "", sample_snapshot())
    saved_set = repo.save_comparison_set(
        "Named pair",
        (first.id, second.id),
        metric="cumulative_interest",
        axis="date",
        visible_ids=(first.id,),
    )
    window, queued = _deferred_window(db, monkeypatch)

    window._compare((first.id, second.id), activate=False, restored=saved_set)
    old_comparison = queued[1][0]()
    repo.save(
        "Updated",
        first.color,
        first.notes,
        first.snapshot,
        scenario_id=first.id,
        save_kind="metadata_only",
    )
    window._refresh_history()
    queued[2][1](queued[2][0]())
    queued[1][1](old_comparison)
    for operation, on_success in queued[3:]:
        on_success(operation())

    assert _cell_text(window.comparison_view.summary, 0, 0) == "Updated"
    assert window.comparison_view.set_name.text() == "Named pair"
    assert window.comparison_view.metric_selector.currentData() == "cumulative_interest"
    assert window.comparison_view.axis.currentData() == "date"
    assert [series.scenario_id for series in window.comparison_view.chart.canvas.series] == [
        first.id
    ]
    _dispose(window)


def test_different_assumption_values_are_readable_per_scenario() -> None:
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    first_snapshot = sample_snapshot()
    second_snapshot = replace(
        first_snapshot,
        terms=replace(
            first_snapshot.terms,
            property_price=Decimal("2500.00"),
            down_payment=Decimal("1500.00"),
        ),
    )
    records = (
        SavedScenario("first", "First", "#3355AA", "", "", "", "0.1.0", first_snapshot),
        SavedScenario("second", "Second", "#AA5533", "", "", "", "0.1.0", second_snapshot),
    )
    view = ComparisonView()
    view.set_comparison(records, tuple(project_scenario(item) for item in records))
    assert view.assumptions.rowCount() == 2
    cells = tuple(view.assumptions.item(0, column) for column in range(3))
    assert all(item is not None for item in cells)
    assert tuple(item.text() for item in cells if item is not None) == (
        "cena nieruchomości",
        "1250.00 PLN",
        "2500.00 PLN",
    )
    _dispose(view)


def test_rate_assumptions_show_percent_and_source_instead_of_model_repr() -> None:
    # A user must read 0.12 as 12%, with its source and follow-on rule.
    from loansim.core.amortization import simulate
    from loansim.core.rates import FixedRate, PeriodicallyFixedRate
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    original = sample_snapshot()
    follow_on = FixedRate(Decimal("0.08"), "user follow-on")
    periodic = PeriodicallyFixedRate(Decimal("0.07"), 1, follow_on)
    changed = replace(
        original,
        rate_plan=periodic,
        result=simulate(original.terms, periodic, original.overpayments),
    )
    records = (
        SavedScenario("first", "First", "#3355AA", "", "", "", "0.1.0", original),
        SavedScenario("second", "Second", "#AA5533", "", "", "", "0.1.0", changed),
    )
    view = ComparisonView()
    view.set_comparison(records, tuple(project_scenario(item) for item in records))

    fixed_text = _cell_text(view.assumptions, 0, 1)
    periodic_text = _cell_text(view.assumptions, 0, 2)
    assert "12.00%" in fixed_text and "manual scenario" in fixed_text
    assert "7.00%" in periodic_text and "8.00%" in periodic_text
    assert "user follow-on" in periodic_text
    assert "FixedRate(" not in fixed_text + periodic_text
    _dispose(view)


def test_close_rate_assumptions_keep_their_entered_precision() -> None:
    # Differing rates must not acquire identical labels through display rounding.
    from loansim.core.amortization import simulate
    from loansim.core.rates import FixedRate
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    original = sample_snapshot()
    rates = (FixedRate(Decimal("0.05001")), FixedRate(Decimal("0.05002")))
    records = tuple(
        SavedScenario(
            str(index),
            str(index),
            "#3355AA",
            "",
            "",
            "",
            "0.1.0",
            replace(
                original,
                rate_plan=rate,
                result=simulate(original.terms, rate, original.overpayments),
            ),
        )
        for index, rate in enumerate(rates)
    )
    view = ComparisonView()
    view.set_comparison(records, tuple(project_scenario(item) for item in records))
    assert "5.001%" in _cell_text(view.assumptions, 0, 1)
    assert "5.002%" in _cell_text(view.assumptions, 0, 2)

    view.metric_selector.setCurrentIndex(view.metric_selector.findData("nominal_annual"))
    assert _cell_text(view.chart.table, 1, 3) == "5.001%"
    assert _cell_text(view.chart.table, 4, 3) == "5.002%"
    _dispose(view)


def test_variable_rate_assumption_shows_index_margin_and_observation() -> None:
    # The index path must stay legible without hiding the assumed observation.
    from loansim.core.amortization import simulate
    from loansim.core.rates import RateObservation, VariableRate
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    original = sample_snapshot()
    variable = VariableRate(
        "Example index",
        Decimal("0.02"),
        (RateObservation(1, Decimal("0.05"), "hypothetical", "user path"),),
        date(2025, 12, 1),
    )
    changed = replace(
        original,
        rate_plan=variable,
        result=simulate(original.terms, variable, original.overpayments),
    )
    records = (
        SavedScenario("first", "First", "#3355AA", "", "", "", "0.1.0", original),
        SavedScenario("second", "Second", "#AA5533", "", "", "", "0.1.0", changed),
    )
    view = ComparisonView()
    view.set_comparison(records, tuple(project_scenario(item) for item in records))

    text = _cell_text(view.assumptions, 0, 2)
    assert "Example index" in text
    assert "2.00%" in text and "5.00%" in text
    assert "user path" in text and "Hipotetyczna" in text
    assert "VariableRate(" not in text
    _dispose(view)


def test_overpayment_and_charge_assumptions_show_components_and_funding() -> None:
    # Material cash-flow choices must be readable rather than Python dataclasses.
    from loansim.core.amortization import simulate
    from loansim.core.models import (
        Charge,
        ChargeCadence,
        ChargeCategory,
        ChargeFunding,
        ChargePayee,
        ExtraPayment,
        OverpaymentPlan,
    )
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    original = sample_snapshot()
    plan = OverpaymentPlan(
        regular_amount=Decimal("50.00"),
        one_time=(ExtraPayment(1, Decimal("25.00")),),
        monthly_cap=Decimal("600.00"),
    )
    charge = Charge(
        Decimal("100.00"),
        ChargeCategory.MANDATORY_CREDIT,
        ChargeCadence.ONCE,
        ChargeFunding.FINANCED,
        ChargePayee.LENDER,
        name="Bank fee",
    )
    changed = replace(
        original,
        overpayments=plan,
        charges=(charge,),
        result=simulate(original.terms, original.rate_plan, plan, charges=(charge,)),
    )
    records = (
        SavedScenario("first", "First", "#3355AA", "", "", "", "0.1.0", original),
        SavedScenario("second", "Second", "#AA5533", "", "", "", "0.1.0", changed),
    )
    view = ComparisonView()
    view.set_comparison(records, tuple(project_scenario(item) for item in records))

    assert _cell_text(view.assumptions, 0, 0) == "nadpłaty"
    overpayment = _cell_text(view.assumptions, 0, 2)
    charges = _cell_text(view.assumptions, 1, 2)
    assert all(value in overpayment for value in ("50.00 PLN", "25.00 PLN", "600.00 PLN"))
    assert all(value in charges for value in ("Bank fee", "100.00 PLN", "Finansowany"))
    assert "OverpaymentPlan(" not in overpayment
    assert "Charge(" not in charges
    _dispose(view)


def test_history_can_assign_and_filter_custom_labels() -> None:
    from loansim.gui.history_view import HistoryView

    _app = QApplication.instance() or QApplication([])
    view = HistoryView()
    view.set_scenarios(
        (
            ScenarioSummary("first", "First", "#3355AA", "", "", labels=("Offer A",)),
            ScenarioSummary("second", "Second", "#AA5533", "", "", labels=("Offer B",)),
        )
    )
    emitted: list[tuple[str, tuple[str, ...]]] = []
    view.labels_requested.connect(lambda identifier, labels: emitted.append((identifier, labels)))
    view.scenarios.setCurrentRow(0)
    assert view.labels_input.text() == "Offer A"
    view.labels_input.setText("Offer A, Preferred")
    view.set_labels_button.click()
    assert emitted == [("first", ("Offer A", "Preferred"))]
    view.label_filter.setCurrentIndex(view.label_filter.findData("Offer B"))
    assert view.scenarios.count() == 1
    assert view.scenarios.item(0).data(Qt.ItemDataRole.UserRole) == "second"
    _dispose(view)


def test_comparison_chart_reuses_exact_result_points_in_graph_and_table() -> None:
    # Catches a chart/table mismatch or an implicit recomputation of balances.
    from loansim.gui.comparison_chart import ComparisonChart

    _app = QApplication.instance() or QApplication([])
    chart = ComparisonChart()
    chart.set_series((_projection("first", "First"),), metric="balance", axis="period")

    assert chart.canvas.series[0].x == (0, 1, 2)
    assert chart.canvas.series[0].y == (
        Decimal("1000.00"),
        Decimal("502.49"),
        Decimal("0.00"),
    )
    assert chart.table.rowCount() == 3
    source = chart.table.item(1, 4)
    assert source is not None and source.text() == "Stała"
    values = []
    for row in range(3):
        item = chart.table.item(row, 3)
        assert item is not None
        values.append(item.text())
    assert values == [
        "1000.00",
        "502.49",
        "0.00",
    ]
    _dispose(chart)


def test_chart_can_use_payment_dates_and_change_metric_without_stale_rows() -> None:
    # Catches retention of an old axis or metric after an interactive change.
    from loansim.gui.comparison_chart import ComparisonChart

    _app = QApplication.instance() or QApplication([])
    chart = ComparisonChart()
    projection = _projection("first", "First")
    chart.set_series((projection,), metric="balance", axis="period")
    chart.set_series((projection,), metric="cumulative_interest", axis="date")

    assert chart.canvas.series[0].x == (
        date(2026, 1, 31).toordinal(),
        date(2026, 2, 28).toordinal(),
        date(2026, 3, 31).toordinal(),
    )
    assert chart.canvas.series[0].y == (
        Decimal("0.00"),
        Decimal("10.00"),
        Decimal("15.02"),
    )
    assert chart.table.rowCount() == 3
    final_item = chart.table.item(2, 3)
    assert final_item is not None
    assert final_item.text() == "15.02"
    _dispose(chart)


def test_chart_labels_axis_range_and_displays_annual_rate_as_percent() -> None:
    # A nominal-rate plot must distinguish 12% from a raw 0.12 fraction.
    from loansim.gui.comparison_chart import ComparisonChart

    _app = QApplication.instance() or QApplication([])
    chart = ComparisonChart()
    projection = _projection("first", "First")
    chart.set_series((projection,), metric="nominal_annual", axis="period")

    assert chart.metric_label.text() == "Stopa nominalna roczna (%)"
    assert chart.axis_range.text() == "Miesiąc kredytu: 1 — 2"
    assert _cell_text(chart.table, 0, 3) == "N/D — przed pierwszą ratą"
    assert _cell_text(chart.table, 1, 3) == "12.00%"

    chart.set_series((projection,), metric="balance", axis="date")
    assert chart.metric_label.text() == "Pozostały kapitał (PLN)"
    assert chart.axis_range.text() == "Data kalendarzowa: 2026-01-31 — 2026-03-31"
    _dispose(chart)


def test_dashboard_metric_and_visibility_controls_synchronize_chart_and_summary() -> None:
    # Hiding a plot series must retain the side-by-side numeric summary.
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    records = (
        SavedScenario("first", "First", "#3355AA", "", "", "", "0.1.0", snapshot),
        SavedScenario("second", "Second", "#AA5533", "", "", "", "0.1.0", snapshot),
    )
    projections = tuple(project_scenario(record) for record in records)
    view = ComparisonView()
    assert view.metric_selector.currentData() == "balance"
    assert view.axis.currentData() == "period"
    view.set_comparison(records, projections)

    assert view.assumptions.rowCount() == 0

    assert len(view.chart.canvas.series) == 2
    assert [series.pattern for series in view.chart.canvas.series] == ["solid", "dash"]
    assert view.summary.rowCount() == 2
    first_item = view.summary.item(0, 0)
    second_item = view.summary.item(1, 0)
    assert first_item is not None and first_item.text() == "First"
    assert second_item is not None and second_item.text() == "Second"
    view.metric_selector.setCurrentIndex(view.metric_selector.findData("cumulative_interest"))
    assert view.chart.canvas.series[0].y[-1] == Decimal("15.02")
    view.visible.item(1).setCheckState(Qt.CheckState.Unchecked)
    assert [series.name for series in view.chart.canvas.series] == ["First"]
    assert not view.summary.isRowHidden(1)
    view.visible.item(0).setCheckState(Qt.CheckState.Unchecked)
    view.visible.item(1).setCheckState(Qt.CheckState.Checked)
    assert [series.pattern for series in view.chart.canvas.series] == ["dash"]
    assert "przerywana" in view.visible.item(1).text().lower()
    _dispose(view)


def test_five_same_color_scenarios_keep_distinct_line_styles() -> None:
    # A fifth scenario must not reuse the first scenario's entire visual style.
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    records = tuple(
        SavedScenario(str(index), f"Scenario {index}", "#3355AA", "", "", "", "0.1.0", snapshot)
        for index in range(5)
    )
    view = ComparisonView()
    view.set_comparison(records, tuple(project_scenario(record) for record in records))

    styles = [(series.color, series.pattern) for series in view.chart.canvas.series]
    assert len(set(styles)) == 5
    assert view.visible.iconSize().width() >= 64
    view.visible.item(0).setCheckState(Qt.CheckState.Unchecked)
    assert view.chart.canvas.series[-1].pattern == styles[-1][1]
    _dispose(view)


def test_missing_saved_member_does_not_reassign_other_line_styles() -> None:
    # Restoring a set after deletion must retain each remaining member's style slot.
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    records = (
        SavedScenario("first", "First", "#3355AA", "", "", "", "0.1.0", snapshot),
        SavedScenario("second", "Second", "#3355AA", "", "", "", "0.1.0", snapshot),
    )
    view = ComparisonView()
    view.set_comparison(
        records,
        tuple(project_scenario(record) for record in records),
        selected_ids=("missing", "first", "second"),
    )

    assert [series.pattern for series in view.chart.canvas.series] == ["dash", "dot"]
    assert "przerywana" in view.visible.item(0).text().lower()
    _dispose(view)


def test_dashboard_restores_saved_view_settings() -> None:
    # Catches restored controls disagreeing with the plotted series and numeric summary.
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    records = (
        SavedScenario("first", "First", "#3355AA", "", "", "", "0.1.0", snapshot),
        SavedScenario("second", "Second", "#AA5533", "", "", "", "0.1.0", snapshot),
    )
    view = ComparisonView()
    view.set_comparison(
        records,
        tuple(project_scenario(record) for record in records),
        metric="cumulative_interest",
        axis="date",
        visible_ids=("second",),
    )

    assert view.metric_selector.currentData() == "cumulative_interest"
    assert view.axis.currentData() == "date"
    assert view.visible.item(0).checkState() == Qt.CheckState.Unchecked
    assert view.visible.item(1).checkState() == Qt.CheckState.Checked
    assert [series.name for series in view.chart.canvas.series] == ["Second"]
    assert view.chart.canvas.series[0].x[0] == date(2026, 1, 31).toordinal()
    assert not view.summary.isRowHidden(0)
    assert view.current_view_state() == ("cumulative_interest", "date", ("second",))
    _dispose(view)


def test_new_comparison_clears_previous_set_name() -> None:
    # A new membership must not be saved under an unrelated open set's name.
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    records = tuple(
        SavedScenario(name, name, "#3355AA", "", "", "", "0.1.0", snapshot)
        for name in ("First", "Second", "Third")
    )
    view = ComparisonView()
    view.set_comparison(records[:2], tuple(project_scenario(item) for item in records[:2]))
    view.set_name.setText("Old saved set")
    view.set_comparison(records[1:], tuple(project_scenario(item) for item in records[1:]))

    assert view.set_name.text() == ""
    assert not view.save_set_button.isEnabled()
    _dispose(view)


def test_new_comparison_starts_with_approved_chart_defaults() -> None:
    # A fresh selection must not inherit the metric and axis of an earlier saved view.
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    records = tuple(
        SavedScenario(name, name, "#3355AA", "", "", "", "0.1.0", snapshot)
        for name in ("First", "Second", "Third")
    )
    view = ComparisonView()
    view.set_comparison(
        records[:2],
        tuple(project_scenario(item) for item in records[:2]),
        metric="cumulative_interest",
        axis="date",
        visible_ids=("Second",),
    )
    view.set_comparison(records[1:], tuple(project_scenario(item) for item in records[1:]))

    assert view.metric_selector.currentData() == "balance"
    assert view.axis.currentData() == "period"
    assert [series.scenario_id for series in view.chart.canvas.series] == ["Second", "Third"]
    _dispose(view)


def test_waterfall_names_the_first_visible_scenario() -> None:
    # Hiding the first plot series must also update the waterfall identity.
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    snapshot = sample_snapshot()
    records = (
        SavedScenario("first", "First", "#3355AA", "", "", "", "0.1.0", snapshot),
        SavedScenario("second", "Second", "#AA5533", "", "", "", "0.1.0", snapshot),
    )
    view = ComparisonView()
    view.set_comparison(records, tuple(project_scenario(item) for item in records))
    assert "First" in view.waterfall.heading.text()

    view.visible.item(0).setCheckState(Qt.CheckState.Unchecked)
    assert "Second" in view.waterfall.heading.text()
    _dispose(view)


def test_history_filters_groups_and_requests_selected_comparison() -> None:
    # Catches selection/filter controls that cannot reach the comparison workflow.
    from loansim.gui.history_view import HistoryView

    _app = QApplication.instance() or QApplication([])
    history = HistoryView()
    history.set_scenarios(
        (
            ScenarioSummary("first", "First", "#3355AA", "", "", group_name="Offers"),
            ScenarioSummary("second", "Second", "#AA5533", "", "", group_name="Offers"),
            ScenarioSummary("third", "Third", "#338855", "", "", group_name="Other"),
        )
    )
    history.group_filter.setCurrentIndex(history.group_filter.findData("Offers"))
    assert history.scenarios.count() == 2
    history.scenarios.item(0).setSelected(True)
    history.scenarios.item(1).setSelected(True)
    requests: list[tuple[str, ...]] = []
    history.compare_requested.connect(requests.append)
    history.compare_button.click()
    assert requests == [("first", "second")]
    _dispose(history)


def test_window_compares_two_saved_snapshots_without_recalculation(tmp_path: Path) -> None:
    # Catches a dashboard that is never wired to stored scenario selection.
    from PySide6.QtTest import QTest

    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    repo.save("First", "#3355AA", "", sample_snapshot())
    repo.save("Second", "#AA5533", "", sample_snapshot())
    window = create_window(db_path=db)
    for _ in range(500):
        app.processEvents()
        if window.history.scenarios.count() == 2 and not window._tasks:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("history did not load")
    window.history.scenarios.item(0).setSelected(True)
    window.history.scenarios.item(1).setSelected(True)
    window.history.compare_button.click()
    for _ in range(500):
        app.processEvents()
        if window.tabs.currentWidget() is window.comparison_view:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("comparison did not load")

    assert len(window.comparison_view.chart.canvas.series) == 2
    assert window.comparison_view.summary.rowCount() == 2
    _dispose(window)


def test_dashboard_marks_deleted_member_and_suppresses_unfair_delta() -> None:
    # Catches a saved set that silently drops missing records or invents a cost difference.
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    record = SavedScenario("first", "First", "#3355AA", "", "", "", "0.1.0", sample_snapshot())
    view = ComparisonView()
    view.set_comparison((record,), (project_scenario(record),), selected_ids=("missing", "first"))

    assert view.summary.rowCount() == 2
    missing_value = view.summary.item(0, 1)
    missing_delta = view.summary.item(0, 6)
    available_delta = view.summary.item(1, 6)
    assert missing_value is not None and missing_value.text().startswith("N/D")
    assert missing_delta is not None and "brak" in missing_delta.text().lower()
    assert available_delta is not None and "brak" in available_delta.text().lower()
    assert len(view.chart.canvas.series) == 1
    _dispose(view)


def test_window_saves_and_reopens_named_set_with_missing_member(tmp_path: Path) -> None:
    # Catches disconnected set controls and silently lost deleted members.
    from PySide6.QtTest import QTest

    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    second = repo.save("Second", "#AA5533", "", sample_snapshot())
    window = create_window(db_path=db)
    for _ in range(500):
        app.processEvents()
        if window.history.scenarios.count() == 2 and not window._tasks:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("history did not load")
    window._compare((first.id, second.id))
    for _ in range(500):
        app.processEvents()
        if window.tabs.currentWidget() is window.comparison_view:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("comparison did not load")
    window.comparison_view.visible.item(1).setCheckState(Qt.CheckState.Unchecked)
    window.comparison_view.set_name.setText("Pair")
    window.comparison_view.save_set_button.click()
    for _ in range(500):
        app.processEvents()
        if len(repo.list_comparison_sets()) == 1 and window.history.comparison_sets.count() == 1:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("comparison set did not save")
    repo.delete(first.id)
    window.history.open_set_button.click()
    for _ in range(500):
        app.processEvents()
        value = window.comparison_view.summary.item(0, 1)
        if value is not None and value.text().startswith("N/D"):
            break
        QTest.qWait(10)
    else:
        raise AssertionError("missing set member was not shown")
    assert window.comparison_view.summary.rowCount() == 2
    assert window.comparison_view.current_view_state()[2] == (first.id,)
    assert window.comparison_view.chart.canvas.series == ()
    _dispose(window)


def test_window_saves_and_reopens_complete_comparison_view(tmp_path: Path) -> None:
    # Catches a named set that restores IDs but keeps the previous plot controls.
    from PySide6.QtTest import QTest

    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    second = repo.save("Second", "#AA5533", "", sample_snapshot())
    window = create_window(db_path=db)
    window._compare((second.id, first.id))
    for _ in range(500):
        app.processEvents()
        if window.tabs.currentWidget() is window.comparison_view and not window._tasks:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("comparison did not load")

    view = window.comparison_view
    view.metric_selector.setCurrentIndex(view.metric_selector.findData("cumulative_interest"))
    view.axis.setCurrentIndex(view.axis.findData("date"))
    view.visible.item(0).setCheckState(Qt.CheckState.Unchecked)
    view.set_name.setText("Saved view")
    view.save_set_button.click()
    for _ in range(500):
        app.processEvents()
        if len(repo.list_comparison_sets()) == 1 and not window._tasks:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("comparison view did not save")
    saved_view = repo.list_comparison_sets()[0]
    assert saved_view.scenario_ids == (second.id, first.id)
    assert saved_view.metric == "cumulative_interest"
    assert saved_view.axis == "date"
    assert saved_view.visible_ids == (first.id,)

    view.metric_selector.setCurrentIndex(view.metric_selector.findData("balance"))
    view.axis.setCurrentIndex(view.axis.findData("period"))
    view.visible.item(0).setCheckState(Qt.CheckState.Checked)
    window.history.open_set_button.click()
    for _ in range(500):
        app.processEvents()
        if (
            not window._tasks
            and view.metric_selector.currentData() == "cumulative_interest"
            and view.axis.currentData() == "date"
        ):
            break
        QTest.qWait(10)
    else:
        raise AssertionError("saved comparison view did not reopen")

    first_item = view.summary.item(0, 0)
    second_item = view.summary.item(1, 0)
    assert first_item is not None and first_item.text() == "Second"
    assert second_item is not None and second_item.text() == "First"
    assert not view.summary.isRowHidden(0)
    assert [series.scenario_id for series in view.chart.canvas.series] == [first.id]
    assert view.set_name.text() == "Saved view"
    _dispose(window)


def test_cost_waterfall_separates_financing_cost_from_principal() -> None:
    # Catches double-counting of funded fees in principal and financing cost.
    from loansim.gui.comparison_view import CostWaterfall
    from test_analysis_comparison import _saved

    _app = QApplication.instance() or QApplication([])
    record = _saved()
    waterfall = CostWaterfall()
    waterfall.set_scenario(record, project_scenario(record))

    assert [step.end for step in waterfall.canvas.steps] == [
        Decimal("11.00"),
        Decimal("111.00"),
        Decimal("121.00"),
    ]
    assert waterfall.total.text() == "Koszt finansowania: 121.00 PLN"
    assert waterfall.principal.text() == "Kapitał na zakup: 1000.00 PLN"
    assert waterfall.initial_debt.text() == (
        "Zadłużenie początkowe (z finansowanymi opłatami): 1100.00 PLN"
    )
    _dispose(waterfall)


def test_cost_waterfall_steps_use_stable_decimal_precision() -> None:
    from loansim.gui.comparison_view import CostWaterfall
    from test_analysis_comparison import _saved

    _app = QApplication.instance() or QApplication([])
    record = _saved()
    projection = project_scenario(record)
    waterfall = CostWaterfall()
    with localcontext() as context:
        context.prec = 2
        waterfall.set_scenario(record, projection)

    assert [step.end for step in waterfall.canvas.steps] == [
        Decimal("11.00"),
        Decimal("111.00"),
        Decimal("121.00"),
    ]
    _dispose(waterfall)


def test_cost_waterfall_steps_use_stable_exponent_range() -> None:
    from loansim.gui.comparison_view import CostWaterfall
    from test_analysis_comparison import _saved

    _app = QApplication.instance() or QApplication([])
    record = _saved()
    projection = project_scenario(record)
    waterfall = CostWaterfall()
    with localcontext() as context:
        context.Emax = 1
        waterfall.set_scenario(record, projection)

    assert waterfall.canvas.steps[-1].end == Decimal("121.00")
    _dispose(waterfall)


def test_active_comparison_refreshes_after_saved_scenario_changes(tmp_path: Path) -> None:
    # Catches a stale chart after an edited scenario is saved to history.
    from dataclasses import replace

    from PySide6.QtTest import QTest

    from loansim.core.amortization import simulate
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    db = tmp_path / "history.sqlite3"
    repo = ScenarioRepository(db)
    first = repo.save("First", "#3355AA", "", sample_snapshot())
    second = repo.save("Second", "#AA5533", "", sample_snapshot())
    window = create_window(db_path=db)
    window._compare((first.id, second.id))
    for _ in range(500):
        app.processEvents()
        if window.tabs.currentWidget() is window.comparison_view and not window._tasks:
            break
        QTest.qWait(10)
    else:
        raise AssertionError("comparison did not load")

    view = window.comparison_view
    view.metric_selector.setCurrentIndex(view.metric_selector.findData("cumulative_interest"))
    view.axis.setCurrentIndex(view.axis.findData("date"))
    view.visible.item(1).setCheckState(Qt.CheckState.Unchecked)
    window.tabs.setCurrentWidget(window.result_view)
    original = sample_snapshot()
    terms = replace(
        original.terms,
        purchase_loan=Decimal("2000.00"),
        property_price=Decimal("2250.00"),
    )
    result = simulate(terms, original.rate_plan, original.overpayments)
    repo.save(
        "First",
        "#3355AA",
        "",
        replace(original, terms=terms, result=result),
        scenario_id=first.id,
        save_kind="recalculated",
    )
    window._refresh_history()
    for _ in range(500):
        app.processEvents()
        if view.chart.canvas.series[0].y[-1] == Decimal("30.05"):
            break
        QTest.qWait(10)
    else:
        raise AssertionError("comparison remained stale")
    assert window.tabs.currentWidget() is window.result_view
    window.tabs.setCurrentWidget(window.comparison_view)
    assert view.chart.canvas.series[0].y[-1] == Decimal("30.05")
    assert view.metric_selector.currentData() == "cumulative_interest"
    assert view.axis.currentData() == "date"
    assert [series.scenario_id for series in view.chart.canvas.series] == [first.id]
    _dispose(window)


def test_dashboard_identifies_carried_future_rate_as_assumption() -> None:
    # Catches a cost view that does not disclose a constant-future-rate path.
    from loansim.core.amortization import simulate
    from loansim.core.models import InstallmentType, LoanTerms, OverpaymentPlan
    from loansim.core.rates import RateObservation, VariableRate
    from loansim.data.codec import ScenarioSnapshot
    from loansim.gui.comparison_view import ComparisonView

    _app = QApplication.instance() or QApplication([])
    terms = LoanTerms(Decimal("1000.00"), 2, date(2027, 1, 1), InstallmentType.ANNUITY)
    rate = VariableRate(
        "Index",
        Decimal("0.02"),
        (RateObservation(1, Decimal("0.05"), "hypothetical", "manual path"),),
        date(2026, 12, 1),
    )
    plan = OverpaymentPlan()
    snapshot = ScenarioSnapshot({}, {}, terms, rate, plan, (), simulate(terms, rate, plan))
    record = SavedScenario("id", "Variable", "#3355AA", "", "", "", "0.1.0", snapshot)
    view = ComparisonView()
    view.set_comparison((record,), (project_scenario(record),))

    assert "Stała przyszła (założenie)" in view.rate_paths.text()
    assert "manual path" in view.rate_paths.text()
    _dispose(view)
