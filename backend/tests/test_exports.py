"""Exports: formula injection is blocked, numbers stay numbers, demo data is labelled."""

import csv
import io

import pytest
from openpyxl import load_workbook

from app.exports import tables, writers

ATTACKS = ["=HYPERLINK(\"http://x\",\"click\")", "+1+1", "-2+3", "@SUM(A1)", "\t=1", "\r=1"]


def sample() -> tables.Table:
    columns = [tables.Column("name", "Product"), tables.Column("sales", "Net sales (₹)", "money"),
               tables.Column("units", "Units", "int"), tables.Column("change", "Growth (%)", "percent")]
    rows = [{"name": attack, "sales": -1250.5, "units": 3, "change": -12.5} for attack in ATTACKS]
    rows.append({"name": "Kurta ₹ — नया", "sales": 978277.456, "units": None, "change": None})
    return tables.Table("Products", columns, rows, ["=note that starts like a formula"])


@pytest.mark.parametrize("attack", ATTACKS)
def test_text_that_looks_like_a_formula_is_neutralised(attack: str) -> None:
    assert writers.safe_text(attack) == "'" + attack
    assert writers.safe_text("Plain kurta") == "Plain kurta"


def test_numbers_stay_numbers_even_when_negative() -> None:
    assert writers.cell(-1250.5, "money") == -1250.5
    assert writers.cell(2.6, "int") == 3
    assert writers.cell("-2+3", "text") == "'-2+3"
    assert writers.cell(None, "money") is None


def test_csv() -> None:
    body = writers.to_csv(sample(), "=Evil Shop", "2026-09-01 to 2026-11-30", is_demo=True).decode("utf-8-sig")
    lines = list(csv.reader(io.StringIO(body)))
    # The business name is not at the start of the line, so the line is safe as it is.
    assert lines[0] == ["DataKart · Products · =Evil Shop"]
    assert writers.DEMO_LABEL in body
    header = lines.index(["Product", "Net sales (₹)", "Units", "Growth (%)"])
    data = lines[header + 1:]
    assert [row[0] for row in data[:len(ATTACKS)]] == ["'" + a for a in ATTACKS]
    assert data[0][1:] == ["-1250.5", "3", "-12.5"]
    assert data[-1] == ["Kurta ₹ — नया", "978277.46", "", ""]
    assert "'=note" in body


def test_excel_keeps_text_as_text_and_numbers_as_numbers() -> None:
    book = load_workbook(io.BytesIO(writers.to_xlsx(sample(), "Shop", "Period", is_demo=True)))
    sheet = book.active
    values = [[c.value for c in row] for row in sheet.iter_rows()]
    header = values.index(["Product", "Net sales (₹)", "Units", "Growth (%)"]) + 1
    for row in sheet.iter_rows(min_row=header + 1, max_row=header + len(ATTACKS)):
        assert row[0].data_type == "s" and row[0].value.startswith("'")  # never a formula
        assert row[1].data_type == "n" and row[1].value == -1250.5
    assert not any(c.data_type == "f" for row in sheet.iter_rows() for c in row)
    assert any(v == writers.DEMO_LABEL for row in values for v in row)


def test_no_demo_label_on_real_data() -> None:
    assert writers.DEMO_LABEL not in writers.to_csv(sample(), "Shop", "Period", is_demo=False).decode("utf-8-sig")


def test_pdf_is_made_even_with_rupee_signs_and_odd_text() -> None:
    body = writers.to_pdf(sample(), "Shop <b>", "Period", is_demo=True)
    assert body.startswith(b"%PDF") and len(body) > 1000


def test_indian_grouping() -> None:
    assert writers.indian(978277.456, 2) == "9,78,277.46"
    assert writers.indian(-1250, 0) == "-1,250"
    assert writers.indian(999, 0) == "999"


def test_every_page_export_has_columns() -> None:
    assert set(tables.BUILDERS) == {"products", "pricing", "stock", "customers", "advice"}
