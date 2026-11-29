"""Paginated Unicode PDF reports from the shared validated report document."""

import json
from decimal import Decimal
from importlib.resources import as_file, files
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    BaseDocTemplate,
    KeepTogether,
    LongTable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from loansim.core.rates import FixedRate, PeriodicallyFixedRate, VariableRate
from loansim.reporting.document import (
    DIFFERENCE_LABELS,
    NOTICE,
    ReportCase,
    ReportDocument,
    historical_rate_notes,
    historical_source_notes,
)

FONT_NAME = "LoanSimNotoSans"
_BLUE = colors.HexColor("#24456B")
_GRAY = colors.HexColor("#526376")
_LIGHT = colors.HexColor("#EDF2F7")


def _paragraph(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(text), style)


def _styles() -> dict[str, ParagraphStyle]:
    return {
        "title": ParagraphStyle(
            "LoanSimTitle", fontName=FONT_NAME, fontSize=18, leading=24, textColor=_BLUE
        ),
        "heading": ParagraphStyle(
            "LoanSimHeading", fontName=FONT_NAME, fontSize=12, leading=17, textColor=_BLUE
        ),
        "body": ParagraphStyle(
            "LoanSimBody", fontName=FONT_NAME, fontSize=8, leading=11, textColor=colors.black
        ),
        "small": ParagraphStyle(
            "LoanSimSmall", fontName=FONT_NAME, fontSize=7, leading=10, textColor=_GRAY
        ),
        "table_header": ParagraphStyle(
            "LoanSimTableHeader",
            fontName=FONT_NAME,
            fontSize=7,
            leading=10,
            textColor=colors.white,
        ),
    }


def _table_style(font_size: float = 7.2) -> TableStyle:
    return TableStyle(
        [
            ("FONTNAME", (0, 0), (-1, -1), FONT_NAME),
            ("FONTSIZE", (0, 0), (-1, -1), font_size),
            ("LEADING", (0, 0), (-1, -1), font_size + 2),
            ("BACKGROUND", (0, 0), (-1, 0), _BLUE),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), (colors.white, _LIGHT)),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CDD7E1")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
    )


def _balance_chart(case: ReportCase) -> Drawing:
    drawing = Drawing(370, 160)
    drawing.add(String(8, 145, "Saldo kredytu", fontName=FONT_NAME, fontSize=10, fillColor=_BLUE))
    drawing.add(String(8, 130, "PLN według miesiąca", fontName=FONT_NAME, fontSize=7))
    drawing.add(Line(40, 28, 355, 28, strokeColor=_GRAY, strokeWidth=0.7))
    drawing.add(Line(40, 28, 40, 120, strokeColor=_GRAY, strokeWidth=0.7))
    balances = [case.snapshot.result.initial_debt] + [
        row.closing_balance for row in case.snapshot.result.rows
    ]
    highest = max(balances)
    points = [
        (40 + 315 * index / (len(balances) - 1), 28 + 92 * float(value / highest))
        for index, value in enumerate(balances)
    ]
    line_color = colors.HexColor(case.color)
    for (x1, y1), (x2, y2) in zip(points, points[1:], strict=False):
        drawing.add(Line(x1, y1, x2, y2, strokeColor=line_color, strokeWidth=1.4))
    drawing.add(
        String(362, 130, f"{highest:.2f}", fontName=FONT_NAME, fontSize=6, textAnchor="end")
    )
    drawing.add(String(39, 15, "0", fontName=FONT_NAME, fontSize=6))
    drawing.add(
        String(
            335,
            15,
            str(case.snapshot.result.effective_months),
            fontName=FONT_NAME,
            fontSize=6,
        )
    )
    return drawing


def _cost_chart(document: ReportDocument, index: int) -> Drawing:
    costs = document.projections[index].costs
    values = (
        ("Odsetki", costs.interest),
        ("Opłaty obowiązkowe", costs.mandatory_charges),
        ("Opłaty opcjonalne", costs.optional_charges),
    )
    maximum = max((amount for _, amount in values), default=Decimal("0"))
    maximum = max(maximum, Decimal("1"))
    longest_value = max(
        pdfmetrics.stringWidth(f"{amount:.2f}", FONT_NAME, 7) for _, amount in values
    )
    bar_width = min(140, max(0, 362 - longest_value - 155 - 6))
    drawing = Drawing(370, 160)
    drawing.add(
        String(8, 145, "Koszt finansowania", fontName=FONT_NAME, fontSize=10, fillColor=_BLUE)
    )
    drawing.add(String(8, 130, "Odsetki i opłaty kredytowe (PLN)", fontName=FONT_NAME, fontSize=7))
    for index, (label, amount) in enumerate(values):
        y = 105 - index * 33
        drawing.add(String(8, y + 6, label, fontName=FONT_NAME, fontSize=7))
        bar = Rect(155, y, bar_width * float(amount / maximum), 15)
        bar.fillColor = _BLUE
        bar.strokeColor = None
        drawing.add(bar)
        drawing.add(
            String(362, y + 5, f"{amount:.2f}", fontName=FONT_NAME, fontSize=7, textAnchor="end")
        )
    return drawing


def _rate_description(case: ReportCase) -> str:
    plan = case.snapshot.rate_plan
    if isinstance(plan, FixedRate):
        return f"Stała: {plan.nominal_annual * 100:f}%; źródło: {plan.source_name}."
    if isinstance(plan, VariableRate):
        return (
            f"Zmienna: indeks {plan.index_name}, marża {plan.margin * 100:f} p.p.; "
            f"stan na {plan.as_of_date.isoformat()}; obserwacji: {len(plan.observations)}."
        )
    assert isinstance(plan, PeriodicallyFixedRate)
    return (
        f"Okresowo stała: {plan.initial_nominal_annual * 100:f}% przez "
        f"{plan.fixed_months} miesięcy; potem {_rate_description_follow_on(plan.follow_on)}"
    )


def _rate_description_follow_on(plan: FixedRate | VariableRate) -> str:
    if isinstance(plan, FixedRate):
        return f"stała {plan.nominal_annual * 100:f}% ({plan.source_name})."
    return f"indeks {plan.index_name} z marżą {plan.margin * 100:f} p.p."


def _rate_sources(case: ReportCase) -> tuple[tuple[str, str], ...]:
    return tuple(
        dict.fromkeys(
            (row.rate_source_kind, row.rate_detail.source_name) for row in case.snapshot.result.rows
        )
    )


def _case_assumptions(case: ReportCase, styles: dict[str, ParagraphStyle]) -> list[Paragraph]:
    terms = case.snapshot.terms
    result = case.snapshot.result
    statements = [
        f"Pochodzenie: {'zapisany scenariusz' if case.source_id else 'niezapisany wynik'}; "
        f"ID: {case.source_id or 'N/D'}; wersja silnika: {case.engine_version}; "
        f"konwencja: {result.convention_id}.",
        f"Kwota kredytu: {terms.purchase_loan:.2f} PLN; okres: {terms.term_months} miesięcy; "
        f"start: {terms.start_date.isoformat()}; raty: {terms.installment_type.value}.",
        _rate_description(case),
        f"Nadpłaty: regularna {case.snapshot.overpayments.regular_amount:.2f} PLN; "
        f"limit miesięczny: {case.snapshot.overpayments.monthly_cap or 'N/D'}; "
        f"jednorazowe: {len(case.snapshot.overpayments.one_time)}.",
        "Źródła stóp w harmonogramie: "
        + "; ".join(
            f"[{number}] {kind} ({name})"
            for number, (kind, name) in enumerate(_rate_sources(case), start=1)
        ),
        "Wprowadzone dane: "
        + json.dumps(case.snapshot.original_inputs, ensure_ascii=False, default=str),
        "Wartości wyprowadzone: "
        + json.dumps(case.snapshot.derived_inputs, ensure_ascii=False, default=str),
    ]
    if case.notes:
        statements.append("Notatka: " + case.notes)
    statements.extend(f"{label}: {value}" for label, value in historical_source_notes(case))
    statements.extend(
        f"Obserwacja stopy {period}: {note}." for period, note in historical_rate_notes(case)
    )
    return [_paragraph(statement, styles["body"]) for statement in statements]


def _schedule_table(case: ReportCase) -> LongTable:
    headings = (
        "Miesiąc",
        "Data płatności",
        "Stopa",
        "Saldo otwarcia",
        "Odsetki",
        "Kapitał",
        "Rata obowiązkowa",
        "Nadpłata\nżądana",
        "Nadpłata\nwykonana",
        "Opłaty",
        "Wypływ gotówki",
        "Saldo zamknięcia",
        "Źródło stopy",
    )
    amount_style = ParagraphStyle(
        "LoanSimScheduleAmount",
        fontName=FONT_NAME,
        fontSize=6.4,
        leading=7.6,
        alignment=TA_RIGHT,
        splitLongWords=1,
    )
    source_numbers = {source: number for number, source in enumerate(_rate_sources(case), start=1)}
    data: list[tuple[object, ...]] = [headings]
    for row in case.snapshot.result.rows:
        data.append(
            (
                str(row.period),
                row.payment_date.isoformat(),
                f"{row.nominal_annual * 100:f}%",
                _paragraph(f"{row.opening_balance:.2f}", amount_style),
                _paragraph(f"{row.interest:.2f}", amount_style),
                _paragraph(f"{row.mandatory_principal:.2f}", amount_style),
                _paragraph(f"{row.mandatory_payment:.2f}", amount_style),
                _paragraph(f"{row.requested_extra:.2f}", amount_style),
                _paragraph(f"{row.applied_extra:.2f}", amount_style),
                _paragraph(f"{row.charge_outflow:.2f}", amount_style),
                _paragraph(f"{row.actual_cash_outflow:.2f}", amount_style),
                _paragraph(f"{row.closing_balance:.2f}", amount_style),
                f"[{source_numbers[row.rate_source_kind, row.rate_detail.source_name]}]",
            )
        )
    table = LongTable(
        data,
        colWidths=(34, 62, 45, 72, 58, 60, 78, 56, 56, 48, 75, 72, 47),
        repeatRows=1,
        hAlign="LEFT",
    )
    style = _table_style(6.4)
    style.add("TOPPADDING", (0, 0), (-1, -1), 2)
    style.add("BOTTOMPADDING", (0, 0), (-1, -1), 2)
    table.setStyle(style)
    return table


def _footer(canvas: Canvas, _document: BaseDocTemplate) -> None:
    canvas.saveState()
    canvas.setFont(FONT_NAME, 7)
    canvas.setFillColor(_GRAY)
    canvas.drawString(30, 20, "LoanSim - szacunkowa symulacja")
    canvas.drawRightString(landscape(A4)[0] - 30, 20, f"Strona {canvas.getPageNumber()}")
    canvas.restoreState()


def render_pdf(document: ReportDocument) -> bytes:
    """Generate a complete PDF without recalculating a loan schedule."""
    font_resource = files("loansim.reporting").joinpath("assets", "NotoSans-Regular.ttf")
    with as_file(font_resource) as font_path:
        if FONT_NAME not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(FONT_NAME, str(font_path)))
        styles = _styles()
        stream = BytesIO()
        pdf = SimpleDocTemplate(
            stream,
            pagesize=landscape(A4),
            leftMargin=28,
            rightMargin=28,
            topMargin=30,
            bottomMargin=32,
            title="LoanSim - raport kredytowy",
        )
        story = [
            _paragraph("LoanSim - raport kredytowy", styles["title"]),
            Spacer(1, 7),
            _paragraph("Wygenerowano: " + document.generated_at.isoformat(), styles["small"]),
            Spacer(1, 12),
            _paragraph(NOTICE, styles["body"]),
            Spacer(1, 15),
            _paragraph("Podsumowanie i porównanie", styles["heading"]),
            Spacer(1, 6),
        ]
        summary_rows: list[list[object]] = [
            [
                "Scenariusz",
                "Dług (PLN)",
                "Odsetki (PLN)",
                "Opłaty (PLN)",
                "Koszt finans. (PLN)",
                "Spłaty (PLN)",
                "Gotówka (PLN)",
                "Miesiące",
            ]
        ]
        summary_amount_style = ParagraphStyle(
            "LoanSimSummaryAmount",
            fontName=FONT_NAME,
            fontSize=7.2,
            leading=9.2,
            alignment=TA_RIGHT,
            splitLongWords=1,
        )
        for case in document.cases:
            result = case.snapshot.result
            summary_rows.append(
                [
                    _paragraph(case.name, styles["small"]),
                    _paragraph(f"{result.initial_debt:.2f}", summary_amount_style),
                    _paragraph(f"{result.total_interest:.2f}", summary_amount_style),
                    _paragraph(f"{result.total_financing_charges:.2f}", summary_amount_style),
                    _paragraph(f"{result.financing_cost:.2f}", summary_amount_style),
                    _paragraph(f"{result.total_lender_repayments:.2f}", summary_amount_style),
                    _paragraph(f"{result.total_cash_outflow:.2f}", summary_amount_style),
                    str(result.effective_months),
                ]
            )
        summary = Table(summary_rows, colWidths=(140, 85, 73, 75, 90, 85, 85, 65), hAlign="LEFT")
        summary.setStyle(_table_style())
        story.extend((summary, Spacer(1, 10)))
        if len(document.cases) > 1:
            differences = (
                ", ".join(
                    DIFFERENCE_LABELS.get(name, name) for name in document.comparison_differences
                )
                or "brak wykrytych różnic"
            )
            story.extend(
                (_paragraph("Różne założenia: " + differences, styles["body"]), Spacer(1, 8))
            )
        story.extend(
            (
                _paragraph(
                    "Koszt finansowania obejmuje odsetki i opłaty kredytowe; "
                    "nie obejmuje spłaty kapitału ani kosztów nabycia.",
                    styles["small"],
                ),
                Spacer(1, 14),
                _paragraph("Założenia i pochodzenie", styles["heading"]),
                Spacer(1, 7),
            )
        )
        for index, case in enumerate(document.cases):
            story.extend(
                (
                    _paragraph(case.name, styles["heading"]),
                    Spacer(1, 4),
                    *_case_assumptions(case, styles),
                    Spacer(1, 10),
                    Table(
                        [[_balance_chart(case), _cost_chart(document, index)]], colWidths=(370, 370)
                    ),
                    Spacer(1, 10),
                )
            )
        story.append(
            KeepTogether(
                [
                    _paragraph("Metoda i ograniczenia", styles["heading"]),
                    Spacer(1, 3),
                    _paragraph(
                        "Dwanaście równych miesięcznych okresów, nominalna stopa roczna / 12 "
                        "i rozliczenie kwot do grosza metodą ROUND_HALF_UP. "
                        "Daty służą prezentacji. "
                        "Brak naliczania według rzeczywistych dni, pełnego RRSO "
                        "i zasad konkretnego banku.",
                        styles["body"],
                    ),
                ]
            )
        )
        for index, case in enumerate(document.cases):
            if index:
                story.append(PageBreak())
            story.extend(
                (
                    _paragraph("Harmonogram: " + case.name, styles["heading"]),
                    Spacer(1, 7),
                    _schedule_table(case),
                )
            )
        for section in document.sections:
            story.extend((PageBreak(), _paragraph(section.title, styles["heading"]), Spacer(1, 8)))
            for assumption in section.assumptions:
                story.extend((_paragraph(assumption, styles["body"]), Spacer(1, 3)))
            story.append(Spacer(1, 7))
            section_rows = [
                [_paragraph(heading, styles["table_header"]) for heading in section.headings],
                *[
                    [
                        _paragraph("N/D" if value is None else str(value), styles["small"])
                        for value in row
                    ]
                    for row in section.rows
                ],
            ]
            table = LongTable(
                section_rows,
                colWidths=(landscape(A4)[0] - 56) / len(section.headings),
                repeatRows=1,
                hAlign="LEFT",
            )
            table.setStyle(_table_style(6.2))
            story.append(table)
        pdf.build(story, onFirstPage=_footer, onLaterPages=_footer)
        return stream.getvalue()
