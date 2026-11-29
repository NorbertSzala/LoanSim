"""Executed Phase 4 analyses retain inputs and their numeric output in reports."""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO

from openpyxl import load_workbook
from pypdf import PdfReader

from loansim.analysis.break_even import evaluate_break_even_grid
from loansim.analysis.risk import HouseholdInputs
from loansim.analysis.risk_sensitivity import evaluate_risk_sensitivity
from loansim.analysis.sensitivity import evaluate_sensitivity
from loansim.analysis.stress import RateControl, StressAdjustments, evaluate_stress
from loansim.core.amortization import simulate
from loansim.core.rates import FixedRate
from loansim.data.repository import SavedScenario
from loansim.reporting.document import ReportCase, build_report
from loansim.reporting.pdf import render_pdf
from loansim.reporting.sections import (
    break_even_section,
    risk_sensitivity_section,
    sensitivity_section,
    stress_section,
)
from loansim.reporting.xlsx import render_xlsx
from test_analysis_break_even import _pair
from test_data_codec import sample_snapshot


def test_stress_section_discloses_inputs_and_every_month() -> None:
    snapshot = sample_snapshot()
    household = HouseholdInputs(monthly_income=Decimal("5000.00"))
    adjustments = StressAdjustments()
    outcome = evaluate_stress(snapshot, household, adjustments)

    section = stress_section(snapshot, household, adjustments, outcome)

    assert len(section.rows) == 2
    assert section.rows[0][0] == 1
    assert section.rows[0][1] == Decimal("507.51")
    assert any("5000.00" in assumption for assumption in section.assumptions)
    assert section.bindings[0].snapshot is snapshot


def test_sensitivity_section_preserves_infeasible_reason_and_saved_identity() -> None:
    snapshot = sample_snapshot()
    saved = SavedScenario("id-1", "Example", "#3355AA", "", "", "", "0.1.0", snapshot)
    grid = evaluate_sensitivity(
        snapshot,
        rates=(Decimal("0.00"), Decimal("0.12")),
        monthly_extras=(Decimal("0.00"),),
    )

    section = sensitivity_section(saved, grid)

    assert len(section.rows) == 2
    assert section.rows[1][0] == Decimal("0.12")
    assert section.rows[1][3] == Decimal("15.02")
    assert section.bindings[0].source_id == "id-1"


def test_sensitivity_export_preserves_axes_and_rejects_changed_saved_baseline() -> None:
    snapshot = sample_snapshot()
    saved = SavedScenario("id-1", "Example", "#3355AA", "", "", "", "0.1.0", snapshot)
    grid = evaluate_sensitivity(
        snapshot,
        rates=(Decimal("0.00"), Decimal("0.12")),
        monthly_extras=(Decimal("0.00"),),
    )
    section = sensitivity_section(saved, grid)
    when = datetime(2026, 11, 27, tzinfo=UTC)
    document = build_report((ReportCase.from_saved(saved),), when, sections=(section,))

    pdf_text = " ".join(PdfReader(BytesIO(render_pdf(document))).pages[-1].extract_text().split())
    sheet = load_workbook(BytesIO(render_xlsx(document)))["Analiza 1"]
    assert "Wrażliwość kosztu" in pdf_text
    assert "Nadpłaty miesięczne (PLN): 0.00" in pdf_text
    assert "Stopy: 0.00, 0.12" in pdf_text
    assert "15.02" in pdf_text
    assert sheet["A1"].value == "Wrażliwość kosztu"
    assert sheet["A3"].value == "Stopy: 0.00, 0.12"
    assert sheet["D8"].value == 15.02

    changed_rate = FixedRate(Decimal("0.00"), "changed")
    changed_snapshot = replace(
        snapshot,
        rate_plan=changed_rate,
        result=simulate(snapshot.terms, changed_rate, snapshot.overpayments),
    )
    changed = replace(saved, snapshot=changed_snapshot)
    stale = build_report((ReportCase.from_saved(changed),), when, sections=(section,))
    assert stale.sections == ()
    assert "Analiza 1" not in load_workbook(BytesIO(render_xlsx(stale))).sheetnames
    assert "Wrażliwość kosztu" not in " ".join(
        page.extract_text() for page in PdfReader(BytesIO(render_pdf(stale))).pages
    )


def test_risk_grid_and_break_even_exports_disclose_inputs_and_reject_stale_baselines() -> None:
    fixed, variable = _pair()
    controls = (RateControl(1, Decimal("0.03")), RateControl(2, Decimal("0.06")))
    household = HouseholdInputs(monthly_income=Decimal("1000.00"))
    risk_grid = evaluate_risk_sensitivity(
        variable.snapshot,
        household,
        StressAdjustments(),
        controls=controls,
        first_index=0,
        second_index=1,
        first_values=(Decimal("0.03"),),
        second_values=(Decimal("0.06"),),
    )
    break_even_grid = evaluate_break_even_grid(
        fixed,
        variable,
        controls=controls,
        first_index=0,
        second_index=1,
        first_values=(Decimal("0.03"),),
        second_values=(Decimal("0.06"),),
    )
    risk_section = risk_sensitivity_section(
        variable.snapshot,
        {"household_income": "1000.00", "controls": ["0.03", "0.06"]},
        risk_grid,
    )
    break_section = break_even_section(
        (fixed, variable), {"controls": ["0.03", "0.06"]}, break_even_grid
    )
    when = datetime(2026, 11, 27, tzinfo=UTC)
    risk_document = build_report((ReportCase.from_saved(variable),), when, sections=(risk_section,))
    pair_document = build_report(
        (ReportCase.from_saved(fixed), ReportCase.from_saved(variable)),
        when,
        sections=(break_section,),
    )

    risk_pdf = " ".join(
        PdfReader(BytesIO(render_pdf(risk_document))).pages[-1].extract_text().split()
    )
    pair_pdf = " ".join(
        PdfReader(BytesIO(render_pdf(pair_document))).pages[-1].extract_text().split()
    )
    risk_sheet = load_workbook(BytesIO(render_xlsx(risk_document)))["Analiza 1"]
    pair_sheet = load_workbook(BytesIO(render_xlsx(pair_document)))["Analiza 1"]
    assert "Wrażliwość ryzyka" in risk_pdf
    assert "household_income" in risk_pdf
    assert "0.03" in risk_pdf and "0.06" in risk_pdf
    assert str(risk_section.rows[0][2]) in risk_pdf
    assert "Pełne parametry i osie" in str(risk_sheet["A3"].value)
    assert risk_sheet["C5"].value == "Maks. obciążenie (PLN)"
    assert risk_sheet["E5"].value == "Maks. przekroczenie (PLN)"
    assert "Maks. obciążenie (PLN)" in risk_pdf
    assert risk_sheet["C6"].value == 603
    assert "Próg opłacalności" in pair_pdf
    assert "koszt zmienny minus koszt stały" in pair_pdf
    assert "0.03" in pair_pdf and "0.06" in pair_pdf
    assert str(break_section.rows[0][2]) in pair_pdf
    assert "Parametry i osie" in str(pair_sheet["A3"].value)
    assert pair_sheet["C7"].value == -3

    changed_rate = FixedRate(Decimal("0.00"), "changed")
    changed_snapshot = replace(
        variable.snapshot,
        rate_plan=changed_rate,
        result=simulate(variable.snapshot.terms, changed_rate, variable.snapshot.overpayments),
    )
    changed_variable = replace(variable, snapshot=changed_snapshot)
    stale_risk = build_report(
        (ReportCase.from_saved(changed_variable),), when, sections=(risk_section,)
    )
    stale_pair = build_report(
        (ReportCase.from_saved(fixed), ReportCase.from_saved(changed_variable)),
        when,
        sections=(break_section,),
    )
    assert stale_risk.sections == ()
    assert stale_pair.sections == ()
    assert "Analiza 1" not in load_workbook(BytesIO(render_xlsx(stale_risk))).sheetnames
    assert "Analiza 1" not in load_workbook(BytesIO(render_xlsx(stale_pair))).sheetnames
    assert "Wrażliwość ryzyka" not in " ".join(
        page.extract_text() for page in PdfReader(BytesIO(render_pdf(stale_risk))).pages
    )
    assert "Próg opłacalności" not in " ".join(
        page.extract_text() for page in PdfReader(BytesIO(render_pdf(stale_pair))).pages
    )
