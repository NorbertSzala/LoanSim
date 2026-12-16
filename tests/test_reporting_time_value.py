"""Optional time-value reports preserve assumptions and source binding."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from loansim.analysis.time_value import analyze_time_value
from loansim.core.amortization import simulate
from loansim.core.models import InstallmentType, LoanTerms, OverpaymentPlan
from loansim.core.rates import FixedRate
from loansim.data.repository import SavedScenario
from loansim.reporting.document import ReportCase, build_report
from loansim.reporting.pdf import render_pdf
from loansim.reporting.xlsx import render_xlsx
from test_data_codec import sample_snapshot


def test_time_value_section_exports_both_values_and_explicit_rates() -> None:
    from loansim.reporting.sections import time_value_section

    snapshot = sample_snapshot()
    saved = SavedScenario("id-1", "Example", "#3355AA", "", "", "", "0.1.0", snapshot)
    outcome = analyze_time_value(
        snapshot, inflation_annual=Decimal("0"), discount_annual=Decimal("0.20")
    )
    section = time_value_section(saved, outcome)
    document = build_report(
        (ReportCase.from_saved(saved),),
        datetime(2026, 12, 13, tzinfo=UTC),
        sections=(section,),
    )

    pdf_text = " ".join(
        page.extract_text() for page in PdfReader(BytesIO(render_pdf(document))).pages
    )
    workbook = load_workbook(BytesIO(render_xlsx(document)))
    sheet = workbook["Analiza 1"]
    assert "Wartość bieżąca i koszt po inflacji" in pdf_text
    assert "-7.82" in pdf_text
    assert "20.00%" in pdf_text
    assert sheet["A1"].value == "Wartość bieżąca i koszt po inflacji"
    assert any("20.00%" in str(cell.value) for row in sheet for cell in row)
    assert any("-7.82" in str(cell.value) for row in sheet for cell in row)
    assert section.bindings[0].source_id == saved.id
    # Independent first/second-month discount values from q = 1.2**(1/12).
    assert section.rows[1][3] == Decimal("499.86")
    assert section.rows[2][3] == Decimal("492.32")


def test_changed_saved_result_cannot_receive_old_time_value_section() -> None:
    from loansim.reporting.sections import time_value_section

    snapshot = sample_snapshot()
    saved = SavedScenario("id-1", "Example", "#3355AA", "", "", "", "0.1.0", snapshot)
    outcome = analyze_time_value(
        snapshot, inflation_annual=Decimal("0"), discount_annual=Decimal("0.20")
    )
    section = time_value_section(saved, outcome)
    changed_rate = FixedRate(Decimal("0"), "changed")
    changed_snapshot = replace(
        snapshot,
        rate_plan=changed_rate,
        result=simulate(snapshot.terms, changed_rate, snapshot.overpayments),
    )
    changed = replace(saved, snapshot=changed_snapshot)

    document = build_report(
        (ReportCase.from_saved(changed),),
        datetime(2026, 12, 13, tzinfo=UTC),
        sections=(section,),
    )

    assert document.sections == ()
    assert "Analiza 1" not in load_workbook(BytesIO(render_xlsx(document))).sheetnames


def test_equal_cost_from_another_snapshot_cannot_be_bound_to_report() -> None:
    from loansim.reporting.sections import time_value_section

    snapshot = sample_snapshot()
    outcome = analyze_time_value(
        snapshot, inflation_annual=Decimal("0"), discount_annual=Decimal("0.20")
    )
    changed_terms = replace(
        snapshot.terms, start_date=snapshot.terms.start_date + timedelta(days=1)
    )
    changed_snapshot = replace(
        snapshot,
        terms=changed_terms,
        result=simulate(changed_terms, snapshot.rate_plan, snapshot.overpayments),
    )
    assert changed_snapshot.result.financing_cost == snapshot.result.financing_cost
    other = SavedScenario("other", "Other", "#3355AA", "", "", "", "0.1.0", changed_snapshot)

    with pytest.raises(ValueError, match="time-value analysis and saved scenario differ"):
        time_value_section(other, outcome)


def test_approved_negative_rate_and_long_term_still_format_report_summary() -> None:
    from loansim.reporting.sections import time_value_section

    terms = LoanTerms(Decimal("1200.00"), 1200, date(2026, 1, 1), InstallmentType.ANNUITY)
    rate = FixedRate(Decimal("0"), "manual")
    snapshot = replace(
        sample_snapshot(),
        terms=terms,
        rate_plan=rate,
        overpayments=OverpaymentPlan(),
        result=simulate(terms, rate),
    )
    saved = SavedScenario("id-long", "Long", "#3355AA", "", "", "", "0.1.0", snapshot)
    outcome = analyze_time_value(
        snapshot, inflation_annual=Decimal("-0.99"), discount_annual=Decimal("-0.99")
    )

    section = time_value_section(saved, outcome)

    assert any("-99.00%" in text for text in section.assumptions)
    assert any("wartość bieżąca" in text for text in section.assumptions)

    document = build_report(
        (ReportCase.from_saved(saved),),
        datetime(2026, 12, 14, tzinfo=UTC),
        sections=(section,),
    )
    pdf_pages = PdfReader(BytesIO(render_pdf(document))).pages
    workbook = load_workbook(BytesIO(render_xlsx(document)))
    assert pdf_pages
    assert len(pdf_pages) < 90
    assert any("E+" in str(value) for row in section.rows for value in row)
    assert "Analiza 1" in workbook.sheetnames
