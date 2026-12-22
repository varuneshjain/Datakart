import io
from datetime import datetime, timezone

import pytest
from openpyxl import Workbook

from app.importers.files import MAX_ROWS, FileProblem, read_table
from app.importers.templates import check_rows

PRODUCTS = (
    "Style Code,Product Name,Category,Gender,Seller SKU,Size,Color,MRP (₹),Cost\n"
    "KRT-1,Cotton Kurta,Kurtas,Women,KRT-1-M,M,Teal,\"₹1,499\",520\n"
    "KRT-1,Cotton Kurta,Kurtas,Women,KRT-1-L,L,Teal,1499.00,520\n"
)

ORDERS_HEADER = "marketplace,order_id,order_date,order_type,customer_id,sku,quantity,selling_price,mrp,status,buyer_name,phone,notes\n"


def orders(*rows: str) -> bytes:
    return (ORDERS_HEADER + "\n".join(rows) + "\n").encode()


def messages(result) -> list[str]:
    return [f"{e.row}:{e.column}:{e.message}" for e in result.errors]


def test_good_products_file() -> None:
    result = check_rows("products", "p.csv", PRODUCTS.encode("utf-8-sig"))

    assert result.errors == []
    assert len(result.rows) == 2
    assert str(result.rows[0]["mrp"]) == "1499.00"
    assert result.rows[0]["gender"] == "women"


def test_missing_column_stops_the_file() -> None:
    result = check_rows("products", "p.csv", b"style_code,sku\nA,B\n")

    assert result.rows == []
    assert "Missing column(s)" in result.errors[0].message


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("KRT-2,Kurta,Kurtas,,KRT-2-M,M,Teal,0,10", "mrp:must be more than 0"),
        ("KRT-2,Kurta,Kurtas,,KRT-2-M,M,Teal,abc,10", "is not an amount"),
        ("KRT-2,Kurta,Kurtas,,KRT-2-M,M,Teal,500,900", "unit_cost:is more than the MRP"),
        ("KRT-2,Kurta,Kurtas,kids,KRT-2-M,M,Teal,500,100", "gender"),
        ("KRT-2,Kurta,Kurtas,,,M,Teal,500,100", "sku:is empty"),
    ],
)
def test_bad_product_rows(line: str, expected: str) -> None:
    content = PRODUCTS.split("\n")[0] + "\n" + line + "\n"
    result = check_rows("products", "p.csv", content.encode())

    assert result.rows == []
    assert any(expected in m for m in messages(result)), messages(result)
    assert result.errors[0].row == 2


def test_repeated_sku_and_mismatched_style() -> None:
    content = PRODUCTS + "KRT-1,Cotton Kurta,Kurtas,Women,KRT-1-M,XL,Teal,1499,520\n"
    content += "KRT-1,Linen Kurta,Kurtas,Women,KRT-1-XL,XL,Teal,1499,520\n"
    result = check_rows("products", "p.csv", content.encode())

    assert len(result.rows) == 2
    assert "4:sku:repeats row 2" in messages(result)
    assert any(m.startswith("5:style_code") for m in messages(result))


def test_good_orders_and_personal_columns_dropped() -> None:
    result = check_rows("orders", "o.csv", orders(
        "Myntra,M-1,15/10/2026 18:30,,C-7,KRT-1-M,1,1049,1499,Delivered,Asha,98290,gift",
        "blinkit,PO-9,20/10/2026,purchase_order,,KRT-1-L,12,870,,delivered,,,",
    ))

    assert result.errors == []
    assert [r["order_type"] for r in result.rows] == ["consumer", "platform_po"]
    assert result.rows[0]["order_date"] == datetime(2026, 10, 15, 13, 0, tzinfo=timezone.utc)
    assert result.removed_personal_columns == ["buyer_name", "phone"]
    assert result.ignored_columns == ["notes"]
    assert all("buyer_name" not in r and "phone" not in r for r in result.rows)


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Ajio,M-1,15/10/2026,,,S,1,100,,delivered,,,", "marketplace"),
        ("Myntra,M-1,31/02/2026,,,S,1,100,,delivered,,,", "is not a date"),
        ("Myntra,M-1,15/10/2099,,,S,1,100,,delivered,,,", "is in the future"),
        ("Myntra,M-1,15/10/2026,,,S,0,100,,delivered,,,", "quantity:must be at least 1"),
        ("Myntra,M-1,15/10/2026,,,S,1.5,100,,delivered,,,", "is not a whole number"),
        ("Myntra,M-1,15/10/2026,,,S,1,2000,1499,delivered,,,", "selling_price:is more than the MRP"),
        ("Blinkit,P-1,15/10/2026,po,C-1,S,1,100,,delivered,,,", "customer_id:must be empty"),
        ("Myntra,M-1,15/10/2026,,,S,1,100,,lost,,,", "status"),
    ],
)
def test_bad_order_rows(line: str, expected: str) -> None:
    result = check_rows("orders", "o.csv", orders(line))

    assert result.rows == []
    assert any(expected in m for m in messages(result)), messages(result)


def test_order_rows_must_agree() -> None:
    result = check_rows("orders", "o.csv", orders(
        "Myntra,M-1,15/10/2026,,C-1,S1,1,100,,delivered,,,",
        "Myntra,M-1,16/10/2026,,C-1,S2,1,100,,delivered,,,",
        "Myntra,M-1,15/10/2026,,C-1,S1,1,100,,delivered,,,",
    ))

    assert len(result.rows) == 1
    assert any(m.startswith("3:order_id") for m in messages(result))
    assert "4:sku:repeats row 2 in the same order" in messages(result)


def test_excel_file_is_read() -> None:
    book = Workbook()
    sheet = book.active
    sheet.append(["marketplace", "order_id", "order_date", "sku", "quantity", "selling_price", "status"])
    sheet.append(["Amazon", 405123, datetime(2026, 9, 1), "S1", 2.0, 499, "shipped"])
    buffer = io.BytesIO()
    book.save(buffer)

    result = check_rows("orders", "o.xlsx", buffer.getvalue())

    assert result.errors == []
    assert result.rows[0]["order_id"] == "405123"
    assert result.rows[0]["quantity"] == 2


@pytest.mark.parametrize(
    ("name", "content", "expected"),
    [
        ("a.csv", b"", "empty"),
        ("a.pdf", b"x", ".csv or .xlsx"),
        ("a.xls", b"x", "Old .xls"),
        ("a.xlsx", b"not excel", "could not be read"),
        ("a.csv", b"sku,size\n", "no rows"),
        ("a.csv", b"x" * (5 * 1024 * 1024 + 1), "larger than 5 MB"),
    ],
)
def test_unusable_files(name: str, content: bytes, expected: str) -> None:
    with pytest.raises(FileProblem, match=expected):
        read_table(name, content)


def test_too_many_rows() -> None:
    content = "sku\n" + "a\n" * (MAX_ROWS + 1)
    with pytest.raises(FileProblem, match="more than"):
        read_table("a.csv", content.encode())


def test_windows_csv_encoding_and_blank_rows() -> None:
    content = "sku,colour\nA,Café\n,\nB,Red\n".encode("cp1252")
    headers, rows = read_table("a.csv", content)

    assert headers == ["sku", "colour"]
    assert [number for number, _ in rows] == [2, 4]
    assert rows[0][1][1] == "Café"


def test_templates_pass_their_own_check() -> None:
    from pathlib import Path

    folder = Path(__file__).resolve().parents[2] / "data" / "templates"
    for template in ("products", "orders"):
        path = folder / f"{template}_template.csv"
        result = check_rows(template, path.name, path.read_bytes())
        assert result.errors == [], result.errors
