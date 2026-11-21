"""Offscreen risk/stress controls and worker-backed result table."""

from collections.abc import Callable
from datetime import date
from decimal import Decimal
from pathlib import Path
from threading import Event

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QLineEdit

from loansim.analysis.risk import HouseholdInputs
from loansim.analysis.stress import StressAdjustments, StressOutcome, evaluate_stress
from loansim.core.amortization import simulate
from loansim.core.models import (
    Charge,
    ChargeCadence,
    ChargeCategory,
    ChargeFunding,
    ChargePayee,
    InstallmentType,
    LoanTerms,
    OverpaymentPlan,
)
from loansim.core.rates import FixedRate
from loansim.data.codec import ScenarioSnapshot


def _snapshot() -> ScenarioSnapshot:
    terms = LoanTerms(Decimal("1000.00"), 1, date(2027, 1, 1), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0"))
    extras = OverpaymentPlan()
    charge = Charge(
        Decimal("10.00"),
        ChargeCategory.MANDATORY_CREDIT,
        ChargeCadence.MONTHLY,
        ChargeFunding.OWN_FUNDS,
        ChargePayee.LENDER,
        due_period=1,
    )
    return ScenarioSnapshot(
        {}, {}, terms, rate, extras, (charge,), simulate(terms, rate, extras, charges=(charge,))
    )


def _until(app: QCoreApplication, condition: Callable[[], bool]) -> None:
    for _ in range(500):
        app.processEvents()
        if condition():
            return
        QTest.qWait(10)
    raise AssertionError("risk worker did not finish")


def test_view_requests_explicit_stress_and_renders_numeric_risk_rows() -> None:
    from loansim.gui.risk_stress_view import RiskStressView

    app = QApplication.instance() or QApplication([])
    view = RiskStressView()
    snapshot = _snapshot()
    view.set_scenario(snapshot, "Example")
    view.income_input.setText("2000")
    view.expenses_input.setText("980")
    view.reserves_input.setText("3000")
    view.budget_input.setText("1010")
    view.income_path_input.setText("1:1000")
    view.charge_replacements_input.setText("1:20")
    view.reserve_reduction_input.setText("1000")
    requests: list[tuple[HouseholdInputs, StressAdjustments]] = []
    view.run_requested.connect(lambda household, changes: requests.append((household, changes)))

    view.run_button.click()

    assert len(requests) == 1
    household, changes = requests[0]
    assert changes.recurring_charge_replacements == ((0, Decimal("20.00")),)
    outcome = evaluate_stress(snapshot, household, changes)
    view.set_outcome(outcome)
    assert view.months_table.rowCount() == 1
    mandatory = view.months_table.item(0, 2)
    actual = view.months_table.item(0, 3)
    assert mandatory is not None and mandatory.text() == "1020.00"
    assert actual is not None and actual.text() == "1020.00"
    ratio_header = view.months_table.horizontalHeaderItem(5)
    assert ratio_header is not None and "obciążenie" in ratio_header.text().lower()
    assert "pośrednio" in view.notice.text().lower()
    assert "10.00" in view.cost_difference.text()
    assert "1.02" in view.income_ratio.text()
    view.close()
    app.processEvents()


def test_window_opens_risk_and_runs_worker_for_current_result(tmp_path: Path) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    window = create_window(tmp_path / "history.sqlite3")
    snapshot = _snapshot()
    window.current_snapshot = snapshot
    window.result_view.set_result(snapshot.result)
    window.result_view.risk_button.click()

    assert window.tabs.currentWidget() is window.risk_stress_view
    window.risk_stress_view.income_input.setText("2000")
    window.risk_stress_view.run_button.click()
    _until(app, lambda: window.risk_stress_view.months_table.rowCount() == 1)

    assert "0.505 (miesiąc 1)" in window.risk_stress_view.income_ratio.text()
    mandatory = window.risk_stress_view.months_table.item(0, 2)
    actual = window.risk_stress_view.months_table.item(0, 3)
    assert mandatory is not None and mandatory.text() == "1010.00"
    assert actual is not None and actual.text() == "1010.00"
    window.close()
    app.processEvents()


def test_window_runs_combined_income_charge_reserve_stress_through_worker(tmp_path: Path) -> None:
    from loansim.gui.main_window import create_window

    app = QApplication.instance() or QApplication([])
    window = create_window(tmp_path / "history.sqlite3")
    snapshot = _snapshot()
    window.current_snapshot = snapshot
    window.result_view.set_result(snapshot.result)
    window.result_view.risk_button.click()
    view = window.risk_stress_view
    view.income_input.setText("2000")
    view.expenses_input.setText("980")
    view.reserves_input.setText("3000")
    view.budget_input.setText("1010")
    view.income_path_input.setText("1:1000")
    view.charge_replacements_input.setText("1:20")
    view.reserve_reduction_input.setText("1000")

    view.run_button.click()
    _until(app, lambda: view.months_table.rowCount() == 1)

    cells = [view.months_table.item(0, column) for column in range(2, 8)]
    assert all(item is not None for item in cells)
    assert [item.text() for item in cells if item is not None] == [
        "1020.00",
        "1020.00",
        "1000",
        "1.02",
        "10.00",
        "1",
    ]
    assert view.cost_difference.text().endswith("10.00 PLN")
    assert "obowiązkowymi opłatami: 10.00 PLN" in view.mandatory_difference.text()
    assert "1.02 (miesiąc 1)" in view.income_ratio.text()
    assert "1 (miesiąc 1)" in view.reserve_months.text()
    window.close()
    app.processEvents()


def test_late_stress_results_are_discarded_after_each_household_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import loansim.gui.main_window as main_window

    app = QApplication.instance() or QApplication([])
    window = main_window.create_window(tmp_path / "history.sqlite3")
    snapshot = _snapshot()
    window.current_snapshot = snapshot
    window.result_view.set_result(snapshot.result)
    window.result_view.risk_button.click()
    view = window.risk_stress_view
    for control, value in (
        (view.income_input, "2000"),
        (view.expenses_input, "980"),
        (view.reserves_input, "3000"),
        (view.budget_input, "1010"),
        (view.income_path_input, "1:1000"),
        (view.charge_replacements_input, "1:20"),
        (view.reserve_reduction_input, "1000"),
        (view.suspend_extras, True),
    ):
        started = Event()
        release = Event()

        def delayed(
            current: ScenarioSnapshot,
            household: HouseholdInputs,
            changes: StressAdjustments,
            started_event: Event = started,
            release_event: Event = release,
        ) -> StressOutcome:
            started_event.set()
            if not release_event.wait(5):
                raise TimeoutError("stress worker was not released")
            return evaluate_stress(current, household, changes)

        monkeypatch.setattr(main_window, "evaluate_stress", delayed)
        view.run_button.click()
        _until(app, started.is_set)
        if isinstance(control, QLineEdit):
            assert isinstance(value, str)
            control.setText(value)
        else:
            assert isinstance(value, bool)
            control.setChecked(value)
        release.set()
        _until(app, lambda: not window._tasks)
        assert view.months_table.rowCount() == 0
        assert view.income_ratio.text() == ""
    window.close()
    app.processEvents()


def test_late_stress_results_are_discarded_after_rate_path_edits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import loansim.gui.main_window as main_window
    from test_analysis_break_even import _pair

    app = QApplication.instance() or QApplication([])
    window = main_window.create_window(tmp_path / "history.sqlite3")
    variable = _pair()[1].snapshot
    window.current_snapshot = variable
    window.result_view.set_result(variable.result)
    window.result_view.risk_button.click()
    view = window.risk_stress_view

    for change in ("toggle", "month"):
        started = Event()
        release = Event()

        def delayed(
            current: ScenarioSnapshot,
            household: HouseholdInputs,
            changes: StressAdjustments,
            started_event: Event = started,
            release_event: Event = release,
        ) -> StressOutcome:
            started_event.set()
            if not release_event.wait(5):
                raise TimeoutError("stress worker was not released")
            return evaluate_stress(current, household, changes)

        monkeypatch.setattr(main_window, "evaluate_stress", delayed)
        view.run_button.click()
        _until(app, started.is_set)
        if change == "toggle":
            view.rate_toggle.setChecked(True)
        else:
            item = view.rate_editor.monthly_table.item(0, 1)
            assert item is not None
            item.setText("0.04")
        release.set()
        _until(app, lambda: not window._tasks)
        assert view.months_table.rowCount() == 0
        assert view.income_ratio.text() == ""
    window.close()
    app.processEvents()


def test_zero_income_month_is_not_presented_as_a_valid_maximum_ratio() -> None:
    from loansim.analysis.stress import IncomeControl
    from loansim.gui.risk_stress_view import RiskStressView

    app = QApplication.instance() or QApplication([])
    terms = LoanTerms(Decimal("1000.00"), 2, date(2027, 1, 1), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0"))
    extras = OverpaymentPlan()
    snapshot = ScenarioSnapshot({}, {}, terms, rate, extras, (), simulate(terms, rate, extras))
    view = RiskStressView()
    view.set_scenario(snapshot, "Example")
    outcome = evaluate_stress(
        snapshot,
        HouseholdInputs(monthly_income=Decimal("2000.00")),
        StressAdjustments(
            income_controls=(
                IncomeControl(1, Decimal("2000.00")),
                IncomeControl(2, Decimal("0.00")),
            )
        ),
    )
    view.set_outcome(outcome)

    second_ratio = view.months_table.item(1, 5)
    assert second_ratio is not None and second_ratio.text() == "N/D"
    assert "N/D" in view.income_ratio.text()
    assert "month 2" in view.income_ratio.text()
    view.close()
    app.processEvents()
