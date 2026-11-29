"""Report document tests against hand-checked saved financial results."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from loansim.data.repository import SavedScenario
from loansim.reporting.document import ReportBinding, ReportCase, ReportSection, build_report
from test_data_codec import sample_snapshot


def _saved_case() -> SavedScenario:
    return SavedScenario(
        "saved-1",
        "Łódź - mieszkanie",
        "#3355AA",
        "2026-11-20T08:00:00+00:00",
        "2026-11-21T09:00:00+00:00",
        "Imported note",
        "0.1.0",
        sample_snapshot(),
    )


def test_report_keeps_exact_saved_rows_totals_and_identity() -> None:
    saved = _saved_case()
    generated_at = datetime(2026, 11, 22, 10, 0, tzinfo=UTC)

    document = build_report((ReportCase.from_saved(saved),), generated_at)

    assert document.generated_at == generated_at
    assert len(document.cases) == len(document.projections) == 1
    assert document.cases[0].source_id == "saved-1"
    assert document.cases[0].name == "Łódź - mieszkanie"
    assert document.cases[0].created_at == "2026-11-20T08:00:00+00:00"
    assert document.cases[0].engine_version == "0.1.0"
    assert document.cases[0].snapshot.original_inputs["price"] == "1250.00"
    assert document.cases[0].snapshot.result.rows[0].payment_date == date(2026, 2, 28)
    assert document.cases[0].snapshot.result.rows[0].mandatory_payment == Decimal("507.51")
    assert document.cases[0].snapshot.result.rows[-1].closing_balance == Decimal("0.00")
    assert document.projections[0].costs.interest == Decimal("15.02")
    assert document.projections[0].costs.financing_cost == Decimal("15.02")


def test_report_rejects_result_that_does_not_reconcile() -> None:
    saved = _saved_case()
    bad_result = replace(saved.snapshot.result, financing_cost=Decimal("16.02"))
    bad_snapshot = replace(saved.snapshot, result=bad_result)
    case = ReportCase.from_saved(replace(saved, snapshot=bad_snapshot))

    with pytest.raises(ValueError, match="reconcile"):
        build_report((case,), datetime(2026, 11, 22, tzinfo=UTC))


def test_report_rejects_empty_or_duplicate_saved_selection() -> None:
    case = ReportCase.from_saved(_saved_case())
    generated_at = datetime(2026, 11, 22, tzinfo=UTC)

    with pytest.raises(ValueError, match="at least one"):
        build_report((), generated_at)
    with pytest.raises(ValueError, match="duplicate"):
        build_report((case, case), generated_at)


def test_report_requires_unambiguous_generation_time() -> None:
    with pytest.raises(ValueError, match="timezone"):
        build_report((ReportCase.from_saved(_saved_case()),), datetime(2026, 11, 22))


def test_multi_scenario_report_names_changed_assumptions() -> None:
    from loansim.core.amortization import simulate
    from loansim.core.rates import FixedRate

    first = _saved_case()
    second_rate = FixedRate(Decimal("0.00"), "alternative")
    second_snapshot = replace(
        first.snapshot,
        rate_plan=second_rate,
        result=simulate(first.snapshot.terms, second_rate),
    )
    second = replace(first, id="saved-2", name="Second", snapshot=second_snapshot)

    document = build_report(
        (ReportCase.from_saved(first), ReportCase.from_saved(second)),
        datetime(2026, 11, 22, tzinfo=UTC),
    )

    assert document.comparison_differences == ("rate_plan",)


def test_optional_analysis_requires_matching_financial_baseline() -> None:
    saved = _saved_case()
    case = ReportCase.from_saved(saved)
    section = ReportSection(
        "Ryzyko",
        ("Dochód netto: 5000 PLN",),
        ("Wskaźnik", "Wartość"),
        (("Maks. obciążenie", Decimal("507.51")),),
        (ReportBinding(saved.snapshot, saved.id),),
    )
    generated_at = datetime(2026, 11, 22, tzinfo=UTC)

    assert build_report((case,), generated_at, sections=(section,)).sections == (section,)
    changed = replace(case, snapshot=replace(case.snapshot, original_inputs={"note": "edited"}))
    assert build_report((changed,), generated_at, sections=(section,)).sections == (section,)
    from loansim.core.amortization import simulate
    from loansim.core.rates import FixedRate

    new_rate = FixedRate(Decimal("0.00"), "changed")
    altered = replace(
        case,
        snapshot=replace(
            case.snapshot,
            rate_plan=new_rate,
            result=simulate(case.snapshot.terms, new_rate),
        ),
    )
    assert build_report((altered,), generated_at, sections=(section,)).sections == ()
    changed_result = replace(case.snapshot.result, financing_cost=Decimal("16.02"))
    changed_financial = replace(case, snapshot=replace(case.snapshot, result=changed_result))
    with pytest.raises(ValueError, match="reconcile"):
        build_report((changed_financial,), generated_at, sections=(section,))
    other = replace(case, source_id="different-saved-id")
    assert build_report((other,), generated_at, sections=(section,)).sections == ()


def test_pair_analysis_matches_saved_members_regardless_of_display_order() -> None:
    first = _saved_case()
    second = replace(first, id="saved-2", name="Second")
    section = ReportSection(
        "Próg opłacalności",
        ("Hipotetyczna ścieżka stopy",),
        ("Wariant", "Koszt"),
        (("fixed", Decimal("15.02")),),
        (ReportBinding(second.snapshot, second.id), ReportBinding(first.snapshot, first.id)),
    )

    document = build_report(
        (ReportCase.from_saved(first), ReportCase.from_saved(second)),
        datetime(2026, 11, 22, tzinfo=UTC),
        sections=(section,),
    )

    assert document.sections == (section,)
