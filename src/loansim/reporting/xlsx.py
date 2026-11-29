"""Self-contained XLSX reports from reconciled scenario snapshots."""

import json
from datetime import date
from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from openpyxl.cell.cell import Cell, MergedCell
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from loansim.reporting.document import (
    DIFFERENCE_LABELS,
    NOTICE,
    ReportCase,
    ReportDocument,
    ReportSection,
    historical_rate_notes,
    historical_source_notes,
)

MONEY_FORMAT = '#,##0.00 "PLN"'
PERCENT_FORMAT = "0.00%"
DATE_FORMAT = "yyyy-mm-dd"
FRACTION_FORMAT = "0.0000########"
_HEADER_FILL = PatternFill("solid", fgColor="24456B")
_HEADER_FONT = Font(color="FFFFFF", bold=True)
_EXACT_TEXT_FILL = PatternFill("solid", fgColor="FFF2CC")
_EXACT_TEXT_FONT = Font(color="9C5700")
EXACT_TEXT_NOTE = (
    "Wartości przekraczające 15 cyfr znaczących zapisano jako dokładny tekst "
    "(żółte komórki). Dane pomocnicze wykresów są tylko przybliżeniem wizualnym."
)


def _text(sheet: Worksheet, coordinate: str, value: str) -> None:
    """Keep user-entered strings literal even when they begin with '='."""
    cell = sheet[coordinate]
    cell.value = value
    cell.data_type = "s"


def _needs_exact_text(value: Decimal) -> bool:
    digits = value.as_tuple().digits
    meaningful = len(digits)
    while meaningful and digits[meaningful - 1] == 0:
        meaningful -= 1
    return meaningful > 15


def _decimal(
    cell: Cell | MergedCell, value: Decimal, number_format: str, exact_cells: list[Cell]
) -> None:
    if not isinstance(cell, Cell):
        raise ValueError("report number cannot be written into a merged cell")
    if _needs_exact_text(value):
        cell.value = format(value, "f")
        cell.data_type = "s"
        cell.number_format = "@"
        cell.fill = _EXACT_TEXT_FILL
        cell.font = _EXACT_TEXT_FONT
        cell.comment = Comment("Dokładna wartość zapisana jako tekst.", "LoanSim")
        exact_cells.append(cell)
    else:
        cell.value = value
        cell.number_format = number_format


def _chart_value(value: Decimal) -> Decimal | float:
    return float(value) if _needs_exact_text(value) else value


def _header(sheet: Worksheet, row: int, headings: tuple[str, ...]) -> None:
    for column, heading in enumerate(headings, start=1):
        cell = sheet.cell(row, column)
        _text(sheet, cell.coordinate, heading)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    sheet.row_dimensions[row].height = 30


def _summary(sheet: Worksheet, document: ReportDocument, exact_cells: list[Cell]) -> None:
    _text(sheet, "A1", "LoanSim - raport kredytowy")
    sheet["A1"].font = Font(size=16, bold=True, color="24456B")
    _text(sheet, "A2", "Wygenerowano")
    _text(sheet, "B2", document.generated_at.isoformat())
    _text(sheet, "A4", NOTICE)
    sheet["A4"].alignment = Alignment(wrap_text=True, vertical="top")
    sheet.merge_cells("A4:H4")
    sheet.row_dimensions[4].height = 45
    _header(
        sheet,
        6,
        (
            "Scenariusz",
            "Dług początkowy (PLN)",
            "Odsetki (PLN)",
            "Opłaty kredytowe (PLN)",
            "Koszt finansowania (PLN)",
            "Spłaty do kredytodawcy (PLN)",
            "Wydatki gotówkowe (PLN)",
            "Miesiące spłaty",
        ),
    )
    for row_number, case in enumerate(document.cases, start=7):
        result = case.snapshot.result
        _text(sheet, f"A{row_number}", case.name)
        for column, value in enumerate(
            (
                result.initial_debt,
                result.total_interest,
                result.total_financing_charges,
                result.financing_cost,
                result.total_lender_repayments,
                result.total_cash_outflow,
            ),
            start=2,
        ):
            _decimal(sheet.cell(row_number, column), value, MONEY_FORMAT, exact_cells)
        sheet.cell(row_number, 8, result.effective_months)
    if len(document.cases) > 1:
        _text(
            sheet,
            f"A{8 + len(document.cases)}",
            "Różne założenia: "
            + (
                ", ".join(
                    DIFFERENCE_LABELS.get(name, name) for name in document.comparison_differences
                )
                or "brak wykrytych różnic"
            ),
        )
    _text(
        sheet,
        f"A{10 + len(document.cases)}",
        "Koszt finansowania obejmuje odsetki i opłaty kredytowe; "
        "nie obejmuje spłaty kapitału ani kosztów nabycia.",
    )
    sheet.column_dimensions["A"].width = 36
    for column_letter in "BCDEFG":
        sheet.column_dimensions[column_letter].width = 22
    sheet.column_dimensions["H"].width = 16
    sheet.freeze_panes = "B7"
    sheet.print_options.horizontalCentered = True


def _assumptions(sheet: Worksheet, document: ReportDocument, exact_cells: list[Cell]) -> None:
    _text(sheet, "A1", "Założenia, metoda i pochodzenie danych")
    sheet["A1"].font = Font(size=15, bold=True, color="24456B")
    _text(sheet, "A2", "Metoda")
    _text(
        sheet,
        "B2",
        "Dwanaście równych okresów miesięcznych, nominalna stopa roczna / 12, "
        "rozliczenie do grosza ROUND_HALF_UP. Daty służą prezentacji harmonogramu.",
    )
    _text(sheet, "A3", "Ograniczenia")
    _text(
        sheet,
        "B3",
        "To szacunek porównawczy, bez naliczania odsetek według rzeczywistych dni, "
        "pełnego RRSO i zasad konkretnego banku.",
    )
    sheet["B2"].alignment = Alignment(wrap_text=True, vertical="top")
    sheet["B3"].alignment = Alignment(wrap_text=True, vertical="top")
    sheet.row_dimensions[2].height = 45
    sheet.row_dimensions[3].height = 45
    row = 5
    for case in document.cases:
        terms = case.snapshot.terms
        result = case.snapshot.result
        _header(sheet, row, (case.name, "Wartość"))
        items: tuple[tuple[str, str | int | Decimal | date], ...] = (
            ("Pochodzenie", "zapisany scenariusz" if case.source_id else "niezapisany wynik"),
            ("ID zapisu", case.source_id or "N/D"),
            ("Zapisano", case.created_at or "N/D"),
            ("Zmodyfikowano", case.modified_at or "N/D"),
            ("Wersja silnika", case.engine_version),
            ("Konwencja", result.convention_id),
            ("Waluta", terms.currency),
            ("Kwota kredytu", terms.purchase_loan),
            ("Cena nieruchomości", terms.property_price or "N/D"),
            ("Wkład własny", terms.down_payment if terms.down_payment is not None else "N/D"),
            ("Okres umowny (miesiące)", terms.term_months),
            ("Data uruchomienia", terms.start_date),
            ("Rodzaj rat", terms.installment_type.value),
            ("Plan stopy", str(case.snapshot.rate_plan)),
            ("Nadpłaty", str(case.snapshot.overpayments)),
            ("Opłaty", str(case.snapshot.charges)),
            (
                "Wprowadzone dane",
                json.dumps(case.snapshot.original_inputs, ensure_ascii=False, default=str),
            ),
            (
                "Wartości wyprowadzone",
                json.dumps(case.snapshot.derived_inputs, ensure_ascii=False, default=str),
            ),
            ("Notatka", case.notes),
        )
        for label, value in items:
            row += 1
            _text(sheet, f"A{row}", label)
            cell = sheet.cell(row, 2)
            if isinstance(value, str):
                _text(sheet, cell.coordinate, value)
            elif isinstance(value, Decimal):
                _decimal(cell, value, MONEY_FORMAT, exact_cells)
            else:
                cell.value = value
                if label == "Data uruchomienia":
                    cell.number_format = DATE_FORMAT
            if label in (
                "Plan stopy",
                "Nadpłaty",
                "Opłaty",
                "Wprowadzone dane",
                "Wartości wyprowadzone",
            ):
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                sheet.row_dimensions[row].height = 42
        for label, note in historical_source_notes(case):
            row += 1
            _text(sheet, f"A{row}", label)
            _text(sheet, f"B{row}", note)
            sheet[f"B{row}"].alignment = Alignment(wrap_text=True, vertical="top")
            sheet.row_dimensions[row].height = 42
        for period, note in historical_rate_notes(case):
            row += 1
            _text(sheet, f"A{row}", f"Obserwacja stopy {period}")
            _text(sheet, f"B{row}", note)
            sheet[f"B{row}"].alignment = Alignment(wrap_text=True, vertical="top")
            sheet.row_dimensions[row].height = 42
        row += 2
    sheet.column_dimensions["A"].width = 32
    sheet.column_dimensions["B"].width = 90
    sheet.freeze_panes = "B5"


def _schedule(
    sheet: Worksheet,
    case: ReportCase,
    document: ReportDocument,
    index: int,
    exact_cells: list[Cell],
) -> None:
    projection = document.projections[index]
    before_exact = len(exact_cells)
    _text(sheet, "A1", f"Harmonogram: {case.name}")
    sheet["A1"].font = Font(size=15, bold=True, color="24456B")
    _text(sheet, "A2", "Kwoty w PLN; stopa nominalna roczna; pełne zapisane wiersze.")
    _header(
        sheet,
        4,
        (
            "Miesiąc",
            "Data płatności",
            "Stopa nominalna",
            "Saldo otwarcia",
            "Odsetki",
            "Kapitał w racie",
            "Rata obowiązkowa",
            "Nadpłata żądana",
            "Nadpłata wykonana",
            "Opłaty gotówkowe",
            "Wypływ gotówki",
            "Saldo zamknięcia",
            "Rodzaj źródła stopy",
            "Źródło stopy",
        ),
    )
    for row_number, row in enumerate(case.snapshot.result.rows, start=5):
        sheet.cell(row_number, 1, row.period)
        date_cell = sheet.cell(row_number, 2, row.payment_date)
        date_cell.number_format = DATE_FORMAT
        _decimal(sheet.cell(row_number, 3), row.nominal_annual, PERCENT_FORMAT, exact_cells)
        for column, value in enumerate(
            (
                row.opening_balance,
                row.interest,
                row.mandatory_principal,
                row.mandatory_payment,
                row.requested_extra,
                row.applied_extra,
                row.charge_outflow,
                row.actual_cash_outflow,
                row.closing_balance,
            ),
            start=4,
        ):
            _decimal(sheet.cell(row_number, column), value, MONEY_FORMAT, exact_cells)
        _text(sheet, f"M{row_number}", row.rate_source_kind)
        _text(sheet, f"N{row_number}", row.rate_detail.source_name)
    last = 4 + len(case.snapshot.result.rows)
    sheet.freeze_panes = "D5"
    sheet.auto_filter.ref = f"A4:N{last}"
    for column_letter, width in (
        ("A", 10),
        ("B", 16),
        ("C", 18),
        ("M", 24),
        ("N", 30),
        ("P", 28),
        ("Q", 18),
        ("R", 10),
        ("S", 31),
        ("T", 31),
    ):
        sheet.column_dimensions[column_letter].width = width
    for column_letter in "DEFGHIJKL":
        sheet.column_dimensions[column_letter].width = 20
    _text(sheet, "P2", "Składnik kosztu finansowania")
    _text(sheet, "Q2", "PLN")
    cost_values = (
        ("Odsetki", projection.costs.interest),
        ("Opłaty obowiązkowe", projection.costs.mandatory_charges),
        ("Opłaty opcjonalne", projection.costs.optional_charges),
    )
    cost_approximate = any(_needs_exact_text(amount) for _label, amount in cost_values)
    if cost_approximate:
        _text(sheet, "T2", "PLN do wykresu (przybliżenie)")
    for row_number, (label, amount) in enumerate(cost_values, start=3):
        _text(sheet, f"P{row_number}", label)
        _decimal(sheet.cell(row_number, 17), amount, MONEY_FORMAT, exact_cells)
        if cost_approximate:
            sheet.cell(row_number, 20, _chart_value(amount)).number_format = MONEY_FORMAT
    balances = (case.snapshot.result.initial_debt,) + tuple(
        row.closing_balance for row in case.snapshot.result.rows
    )
    balance_approximate = any(_needs_exact_text(value) for value in balances)
    _text(sheet, "R4", "Miesiąc do wykresu")
    _text(
        sheet,
        "S4",
        "Saldo do wykresu (przybliżenie)" if balance_approximate else "Saldo do wykresu (PLN)",
    )
    for period, amount in enumerate(balances):
        sheet.cell(period + 5, 18, period)
        sheet.cell(period + 5, 19, _chart_value(amount)).number_format = MONEY_FORMAT
    if len(exact_cells) > before_exact:
        _text(sheet, "A3", EXACT_TEXT_NOTE)
        sheet.merge_cells("A3:N3")
        sheet["A3"].alignment = Alignment(wrap_text=True, vertical="top")
        sheet.row_dimensions[3].height = 42
    balance_chart = LineChart()
    balance_chart.title = "Saldo kredytu (przybliżenie)" if balance_approximate else "Saldo kredytu"
    balance_chart.y_axis.title = "PLN"
    balance_chart.x_axis.title = "Miesiąc"
    balance_chart.add_data(
        Reference(sheet, min_col=19, min_row=4, max_row=last + 1), titles_from_data=True
    )
    balance_chart.set_categories(Reference(sheet, min_col=18, min_row=5, max_row=last + 1))
    balance_chart.width = 16
    balance_chart.height = 8
    sheet.add_chart(balance_chart, "P8")
    cost_chart = BarChart()
    cost_chart.title = (
        "Koszt finansowania (przybliżenie)" if cost_approximate else "Koszt finansowania"
    )
    cost_chart.y_axis.title = "PLN"
    cost_chart.add_data(
        Reference(sheet, min_col=20 if cost_approximate else 17, min_row=2, max_row=5),
        titles_from_data=True,
    )
    cost_chart.set_categories(Reference(sheet, min_col=16, min_row=3, max_row=5))
    cost_chart.width = 16
    cost_chart.height = 8
    sheet.add_chart(cost_chart, "P26")


def _analysis(sheet: Worksheet, section: ReportSection, exact_cells: list[Cell]) -> None:
    _text(sheet, "A1", section.title)
    sheet["A1"].font = Font(size=15, bold=True, color="24456B")
    last_column = get_column_letter(max(2, len(section.headings)))
    for row_number, assumption in enumerate(section.assumptions, start=2):
        _text(sheet, f"A{row_number}", assumption)
        sheet.merge_cells(f"A{row_number}:{last_column}{row_number}")
        sheet[f"A{row_number}"].alignment = Alignment(wrap_text=True, vertical="top")
        sheet.row_dimensions[row_number].height = 48
    header_row = len(section.assumptions) + 3
    _header(sheet, header_row, section.headings)
    for row_number, row in enumerate(section.rows, start=header_row + 1):
        for column, value in enumerate(row, start=1):
            cell = sheet.cell(row_number, column)
            if isinstance(value, str):
                _text(sheet, cell.coordinate, value)
            elif value is None:
                _text(sheet, cell.coordinate, "N/D")
            elif isinstance(value, Decimal):
                heading = section.headings[column - 1].casefold()
                number_format = (
                    FRACTION_FORMAT
                    if "ułamek" in heading or "relacja" in heading or "(mies.)" in heading
                    else "#,##0.00"
                )
                _decimal(cell, value, number_format, exact_cells)
            else:
                cell.value = value
    for column in range(1, len(section.headings) + 1):
        sheet.column_dimensions[get_column_letter(column)].width = 30
    sheet.freeze_panes = f"B{header_row + 1}"
    sheet.auto_filter.ref = (
        f"A{header_row}:{get_column_letter(len(section.headings))}{header_row + len(section.rows)}"
    )


def render_xlsx(document: ReportDocument) -> bytes:
    """Return a formula-free workbook without changing any loan result."""
    workbook = Workbook()
    exact_cells: list[Cell] = []
    summary = workbook.active
    assert isinstance(summary, Worksheet)
    summary.title = "Podsumowanie"
    _summary(summary, document, exact_cells)
    assumptions = workbook.create_sheet("Założenia")
    _assumptions(assumptions, document, exact_cells)
    for index, case in enumerate(document.cases, start=1):
        _schedule(
            workbook.create_sheet(f"Harmonogram {index}"), case, document, index - 1, exact_cells
        )
    for index, section in enumerate(document.sections, start=1):
        _analysis(workbook.create_sheet(f"Analiza {index}"), section, exact_cells)
    if exact_cells:
        _text(summary, "A5", EXACT_TEXT_NOTE)
        summary.merge_cells("A5:H5")
        summary["A5"].alignment = Alignment(wrap_text=True, vertical="top")
        summary.row_dimensions[5].height = 46
    stream = BytesIO()
    workbook.save(stream)
    return stream.getvalue()
