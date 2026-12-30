"""Write a Table as CSV, Excel or PDF.

Spreadsheet formula injection: a spreadsheet runs a cell that starts with = + - or @ as a
formula, and tab or carriage return can hide one. Any text cell that starts with one of these
is written with a leading apostrophe, so it is shown as text and never run. Numbers stay numbers.
"""

import csv
import io
from datetime import date

from app.exports.tables import Table

DANGEROUS_STARTS = ("=", "+", "-", "@", "\t", "\r")
DEMO_LABEL = "SYNTHETIC DEMO DATA: made-up numbers for practice, not from a real marketplace."


def safe_text(value: str) -> str:
    """Text that a spreadsheet will show, never run."""
    return "'" + value if value.startswith(DANGEROUS_STARTS) else value


def cell(value, kind: str):
    """A value ready to write: numbers as numbers, everything else as safe text."""
    if value is None:
        return None
    if kind in ("int", "number", "money", "percent") and isinstance(value, (int, float)):
        if kind == "int":
            return int(round(value))
        return round(float(value), 2)
    return safe_text(str(value))


def heading(table: Table, business: str, period: str, is_demo: bool) -> list[str]:
    lines = [safe_text(f"DataKart · {table.title} · {business}"), safe_text(period)]
    if is_demo:
        lines.append(DEMO_LABEL)
    return lines + [safe_text(note) for note in table.notes]


def to_csv(table: Table, business: str, period: str, is_demo: bool) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    for line in heading(table, business, period, is_demo):
        writer.writerow([line])
    writer.writerow([])
    writer.writerow([safe_text(c.label) for c in table.columns])
    for row in table.rows:
        writer.writerow(["" if (v := cell(row.get(c.key), c.kind)) is None else v for c in table.columns])
    # A byte-order mark makes Excel read ₹ and other non-English letters correctly.
    return ("\ufeff" + out.getvalue()).encode("utf-8")


FORMATS = {"int": "#,##0", "number": "#,##0.00", "money": "#,##0.00", "percent": "0.0"}


def to_xlsx(table: Table, business: str, period: str, is_demo: bool) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = table.title[:31]
    lines = heading(table, business, period, is_demo)
    for i, line in enumerate(lines, start=1):
        c = sheet.cell(row=i, column=1, value=line)
        c.data_type = "s"  # text, never a formula
        if i == 1:
            c.font = Font(bold=True, size=13)
        if is_demo and line == DEMO_LABEL:
            c.font = Font(bold=True, color="7A4B00")
            c.fill = PatternFill("solid", fgColor="F8E3A3")
    top = len(lines) + 2
    for j, column in enumerate(table.columns, start=1):
        c = sheet.cell(row=top, column=j, value=safe_text(column.label))
        c.data_type = "s"
        c.font = Font(bold=True)
    for i, row in enumerate(table.rows, start=top + 1):
        for j, column in enumerate(table.columns, start=1):
            value = cell(row.get(column.key), column.kind)
            c = sheet.cell(row=i, column=j, value=value)
            if isinstance(value, str):
                c.data_type = "s"
            elif value is not None:
                c.number_format = FORMATS[column.kind]
    sheet.freeze_panes = sheet.cell(row=top + 1, column=1)
    for j, column in enumerate(table.columns, start=1):
        longest = max([len(column.label)] + [len(str(r.get(column.key) or "")) for r in table.rows[:200]])
        sheet.column_dimensions[get_column_letter(j)].width = min(max(10, longest + 2), 60)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def indian(value: float, decimals: int) -> str:
    """Indian digit grouping: 9,78,277.50."""
    sign = "-" if value < 0 else ""
    whole, _, fraction = f"{abs(value):.{decimals}f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        whole = ",".join(([head] if head else []) + groups) + "," + tail
    return sign + whole + ("." + fraction if fraction else "")


def pdf_text(value, kind: str) -> str:
    if value is None or value == "":
        return "–"
    if isinstance(value, (int, float)):
        if kind == "int":
            return indian(value, 0)
        if kind == "percent":
            return f"{value:.1f}%"
        return indian(value, 2 if kind in ("money", "number") else 0)
    return str(value)


def to_pdf(table: Table, business: str, period: str, is_demo: bool) -> bytes:
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

    # The built-in PDF fonts have no rupee sign, so PDFs say Rs.
    def plain(text: str) -> str:
        return escape(text.replace("₹", "Rs"))

    styles = getSampleStyleSheet()
    small = styles["BodyText"].clone("small", fontSize=7.5, leading=9)
    head = styles["BodyText"].clone("head", fontSize=7.5, leading=9, fontName="Helvetica-Bold")
    columns = [c for c in table.columns if c.pdf]
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm,
                            title=f"DataKart {table.title}", author="DataKart")
    story = [Paragraph(plain(f"DataKart · {table.title} · {business}"), styles["Title"]),
             Paragraph(plain(period), styles["BodyText"])]
    if is_demo:
        story.append(Paragraph(f'<font color="#7A4B00"><b>{plain(DEMO_LABEL)}</b></font>', styles["BodyText"]))
    story += [Paragraph(plain(note), small) for note in table.notes]
    story.append(Spacer(1, 4 * mm))
    data = [[Paragraph(plain(c.label), head) for c in columns]]
    for row in table.rows:
        data.append([Paragraph(plain(pdf_text(row.get(c.key), c.kind)), small) for c in columns])
    if len(data) == 1:
        story.append(Paragraph("No rows.", styles["BodyText"]))
    else:
        grid = LongTable(data, repeatRows=1)
        grid.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#12284C")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F6FA")]),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D9E0EA")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))
        story.append(grid)
    stamp = date.today().strftime("%d/%m/%Y")

    def footer(canvas, document):
        canvas.setFont("Helvetica", 7)
        canvas.drawString(12 * mm, 7 * mm, f"Made by DataKart on {stamp}. Page {document.page}.")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return out.getvalue()


WRITERS = {
    "csv": (to_csv, "text/csv; charset=utf-8"),
    "xlsx": (to_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "pdf": (to_pdf, "application/pdf"),
}
