"""Read an uploaded CSV or Excel file into plain rows of text."""

import csv
import io
import re
from datetime import date, datetime
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 20_000


class FileProblem(ValueError):
    """The whole file cannot be used. The message is shown to the user."""


def clean_header(name: object) -> str:
    """'Order ID ' -> 'order_id', 'Selling Price (₹)' -> 'selling_price'."""
    text = re.sub(r"\(.*?\)", "", str(name or "")).strip().lower()
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat(sep=" ") if value.time() != datetime.min.time() else value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def read_table(file_name: str, content: bytes) -> tuple[list[str], list[tuple[int, list[str]]]]:
    """Return the cleaned headers and (row number, cells) for each data row.

    Row numbers match what the user sees in Excel: the header is row 1.
    """
    if not content:
        raise FileProblem("The file is empty.")
    if len(content) > MAX_BYTES:
        raise FileProblem("The file is larger than 5 MB. Split it into smaller files.")

    name = file_name.lower()
    if name.endswith(".xlsx"):
        raw_rows = read_excel(content)
    elif name.endswith(".csv"):
        raw_rows = read_csv(content)
    elif name.endswith(".xls"):
        raise FileProblem("Old .xls files are not supported. In Excel, save it as .xlsx or .csv.")
    else:
        raise FileProblem("Upload a .csv or .xlsx file.")

    rows = iter(raw_rows)
    headers: list[str] = []
    for header_row in rows:
        if any(cell_text(cell) for cell in header_row):
            headers = [clean_header(cell) for cell in header_row]
            break
    if not headers:
        raise FileProblem("The file has no header row.")

    data: list[tuple[int, list[str]]] = []
    for number, row in enumerate(rows, start=2):
        cells = [cell_text(cell) for cell in row]
        if not any(cells):
            continue
        if len(data) == MAX_ROWS:
            raise FileProblem(f"The file has more than {MAX_ROWS:,} rows. Split it into smaller files.")
        data.append((number, cells))
    if not data:
        raise FileProblem("The file has a header but no rows.")
    return headers, data


def read_csv(content: bytes) -> list[list[str]]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Older Excel versions save CSV files this way.
        text = content.decode("cp1252", errors="replace")
    try:
        return list(csv.reader(io.StringIO(text, newline="")))
    except csv.Error as error:
        raise FileProblem(f"The CSV file could not be read: {error}.") from error


def read_excel(content: bytes) -> list[tuple]:
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException, KeyError, OSError) as error:
        raise FileProblem("The Excel file could not be read. Open it in Excel and save it again.") from error
    try:
        sheet = workbook.worksheets[0]
        rows = []
        for row in sheet.iter_rows(values_only=True):
            rows.append(row)
            if len(rows) > MAX_ROWS + 50:
                break
        return rows
    finally:
        workbook.close()
