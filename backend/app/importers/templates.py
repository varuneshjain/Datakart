"""The two import templates: products and orders.

Each template lists its columns, other names a column may have in a
marketplace export, and how each row is checked.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation

from app.importers.files import read_table

IST = timezone(timedelta(hours=5, minutes=30))
GST_START = date(2017, 7, 1)

MARKETPLACES = {
    "amazon": "amazon", "amazon_in": "amazon", "flipkart": "flipkart", "meesho": "meesho",
    "myntra": "myntra", "blinkit": "blinkit", "zepto": "zepto",
}
STATUSES = {
    "placed": "placed", "pending": "placed", "new": "placed",
    "shipped": "shipped", "dispatched": "shipped", "in_transit": "shipped",
    "delivered": "delivered",
    "returned": "returned", "customer_return": "returned",
    "cancelled": "cancelled", "canceled": "cancelled",
    "rto": "rto", "returned_to_origin": "rto", "return_to_origin": "rto",
}
ORDER_TYPES = {
    "consumer": "consumer", "customer": "consumer", "": "consumer",
    "purchase_order": "platform_po", "po": "platform_po", "platform_po": "platform_po",
}
GENDERS = {"men": "men", "male": "men", "women": "women", "female": "women", "unisex": "unisex",
           "boys": "boys", "girls": "girls", "": None}

# Columns that hold a person's details. They are dropped and never saved.
PERSONAL = {
    "name", "customer_name", "buyer_name", "recipient_name", "ship_to_name", "email",
    "customer_email", "buyer_email", "phone", "mobile", "phone_number", "customer_phone",
    "buyer_phone", "contact", "address", "address_1", "address_2", "address_line_1",
    "address_line_2", "ship_address", "shipping_address", "billing_address", "street",
}


@dataclass
class RowError:
    row: int
    column: str | None
    message: str


@dataclass
class CheckedFile:
    template: str
    rows: list[dict] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    rows_read: int = 0
    ignored_columns: list[str] = field(default_factory=list)
    removed_personal_columns: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Column:
    name: str
    required: bool
    other_names: tuple[str, ...] = ()


class Bad(ValueError):
    """One value is wrong. The message is shown to the user."""


# Value checks -----------------------------------------------------------

def text(value: str, longest: int) -> str:
    value = " ".join(value.split())
    if len(value) > longest:
        raise Bad(f"must be at most {longest} characters")
    if re.search(r"[\x00-\x1f\x7f]", value):
        raise Bad("contains a character that is not allowed")
    return value


def money(value: str, allow_zero: bool = True) -> Decimal:
    cleaned = value.replace("₹", "").replace("Rs.", "").replace("Rs", "").replace(",", "").strip()
    try:
        amount = Decimal(cleaned)
    except InvalidOperation:
        raise Bad(f'"{value}" is not an amount') from None
    if not amount.is_finite() or amount < 0 or (amount == 0 and not allow_zero):
        raise Bad("must be more than 0" if not allow_zero else "cannot be negative")
    if amount != amount.quantize(Decimal("0.01")):
        raise Bad("can have at most 2 decimal places")
    if amount >= Decimal("1e12"):
        raise Bad("is too large")
    return amount.quantize(Decimal("0.01"))


def whole_number(value: str) -> int:
    if not re.fullmatch(r"\d{1,6}", value.replace(",", "")):
        raise Bad(f'"{value}" is not a whole number')
    number = int(value.replace(",", ""))
    if number < 1:
        raise Bad("must be at least 1")
    return number


def choice(value: str, options: dict) -> str | None:
    key = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    if key not in options:
        allowed = ", ".join(sorted({k for k in options if k}))
        raise Bad(f'"{value}" is not one of: {allowed}')
    return options[key]


def order_time(value: str) -> datetime:
    """Accepts 31/12/2025, 31-12-2025, 2025-12-31, with or without a time. Times are in India."""
    value = value.strip()
    for pattern in ("%d/%m/%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%d-%m-%Y %H:%M", "%Y-%m-%d %H:%M:%S",
                    "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            moment = datetime.strptime(value, pattern)
            break
        except ValueError:
            continue
    else:
        for pattern in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y"):
            try:
                moment = datetime.combine(datetime.strptime(value, pattern).date(), time(12, 0))
                break
            except ValueError:
                continue
        else:
            raise Bad(f'"{value}" is not a date. Use DD/MM/YYYY')
    moment = moment.replace(tzinfo=IST)
    if moment.date() < GST_START:
        raise Bad("is before 01/07/2017")
    if moment > datetime.now(IST) + timedelta(days=1):
        raise Bad("is in the future")
    return moment.astimezone(timezone.utc)


def pincode(value: str) -> str:
    value = value.replace(" ", "")
    if not re.fullmatch(r"[1-9]\d{5}", value):
        raise Bad("must be a 6-digit Indian PIN code")
    return value


# Templates ---------------------------------------------------------------

PRODUCT_COLUMNS = [
    Column("style_code", True, ("style", "style_id", "product_code", "parent_sku")),
    Column("product_name", True, ("product", "title", "product_title", "item_name")),
    Column("category", True, ("product_category", "article_type")),
    Column("gender", False),
    Column("sku", True, ("seller_sku", "sku_id", "sku_code", "variant_sku")),
    Column("size", True),
    Column("colour", True, ("color",)),
    Column("mrp", True, ("max_retail_price",)),
    Column("unit_cost", False, ("cost", "cost_price", "purchase_cost")),
]

ORDER_COLUMNS = [
    Column("marketplace", True, ("channel", "platform", "sales_channel")),
    Column("order_id", True, ("order_number", "order_no", "suborder_id", "sub_order_no", "po_number")),
    Column("order_date", True, ("order_time", "purchase_date", "ordered_on", "order_created_date")),
    Column("order_type", False),
    Column("customer_id", False, ("buyer_id", "customer_ref")),
    Column("sku", True, ("seller_sku", "sku_id", "sku_code")),
    Column("quantity", True, ("qty", "units", "item_quantity")),
    Column("selling_price", True, ("unit_price", "item_price", "price_per_unit", "selling_price_per_unit")),
    Column("mrp", False, ("max_retail_price",)),
    Column("status", True, ("order_status", "item_status")),
    Column("ship_state", False, ("ship_to_state", "shipping_state", "state")),
    Column("customer_city", False, ("ship_city", "city")),
    Column("customer_pincode", False, ("ship_pincode", "pincode", "pin_code", "ship_postal_code", "postal_code")),
]


def match_columns(headers: list[str], columns: list[Column], result: CheckedFile) -> dict[str, int] | None:
    """Find each template column in the file. Returns column -> position."""
    positions: dict[str, int] = {}
    for column in columns:
        for index, header in enumerate(headers):
            if header in (column.name, *column.other_names) and column.name not in positions:
                positions[column.name] = index
    used = set(positions.values())
    for index, header in enumerate(headers):
        if index in used or not header:
            continue
        if header in PERSONAL:
            result.removed_personal_columns.append(header)
        else:
            result.ignored_columns.append(header)
    missing = [c.name for c in columns if c.required and c.name not in positions]
    if missing:
        result.errors.append(RowError(1, None, "Missing column(s): " + ", ".join(missing)))
        return None
    return positions


def check_rows(template: str, file_name: str, content: bytes) -> CheckedFile:
    columns = PRODUCT_COLUMNS if template == "products" else ORDER_COLUMNS
    check_row = check_product if template == "products" else check_order
    result = CheckedFile(template=template)
    headers, data = read_table(file_name, content)
    result.rows_read = len(data)
    positions = match_columns(headers, columns, result)
    if positions is None:
        return result

    for number, cells in data:
        values = {name: (cells[i] if i < len(cells) else "") for name, i in positions.items()}
        row, problems = {}, []
        for column in columns:
            value = values.get(column.name, "")
            if value:
                row[column.name] = value
            elif column.required:
                problems.append(RowError(number, column.name, "is empty"))
        if not problems:
            problems = check_row(number, row)
        if problems:
            result.errors.extend(problems)
        else:
            row["_row"] = number
            result.rows.append(row)

    (check_product_file if template == "products" else check_order_file)(result)
    return result


def convert(number: int, row: dict, rules: dict) -> list[RowError]:
    problems = []
    for name, rule in rules.items():
        if name in row:
            try:
                row[name] = rule(row[name])
            except Bad as error:
                problems.append(RowError(number, name, str(error)))
    return problems


def check_product(number: int, row: dict) -> list[RowError]:
    problems = convert(number, row, {
        "style_code": lambda v: text(v, 60), "product_name": lambda v: text(v, 200),
        "category": lambda v: text(v, 80), "gender": lambda v: choice(v, GENDERS),
        "sku": lambda v: text(v, 80), "size": lambda v: text(v, 20), "colour": lambda v: text(v, 40),
        "mrp": lambda v: money(v, allow_zero=False), "unit_cost": money,
    })
    if not problems and row.get("unit_cost", 0) > row["mrp"]:
        problems.append(RowError(number, "unit_cost", "is more than the MRP"))
    return problems


def check_order(number: int, row: dict) -> list[RowError]:
    problems = convert(number, row, {
        "marketplace": lambda v: choice(v, MARKETPLACES), "order_id": lambda v: text(v, 100),
        "order_date": order_time, "order_type": lambda v: choice(v, ORDER_TYPES),
        "customer_id": lambda v: text(v, 100), "sku": lambda v: text(v, 80),
        "quantity": whole_number, "selling_price": money, "mrp": lambda v: money(v, allow_zero=False),
        "status": lambda v: choice(v, STATUSES), "ship_state": lambda v: text(v, 60),
        "customer_city": lambda v: text(v, 80), "customer_pincode": pincode,
    })
    if problems:
        return problems
    row.setdefault("order_type", "consumer")
    if row["order_type"] == "platform_po" and row.get("customer_id"):
        problems.append(RowError(number, "customer_id", "must be empty for a purchase order"))
    if "mrp" in row and row["selling_price"] > row["mrp"]:
        problems.append(RowError(number, "selling_price", "is more than the MRP"))
    return problems


def drop_rows(result: CheckedFile, bad: set[int]) -> None:
    result.rows = [row for row in result.rows if row["_row"] not in bad]


def check_product_file(result: CheckedFile) -> None:
    """One SKU per row, and every row of a style agrees on its name and category."""
    seen: dict[str, int] = {}
    styles: dict[str, tuple] = {}
    bad: set[int] = set()
    for row in result.rows:
        key = row["sku"].lower()
        if key in seen:
            result.errors.append(RowError(row["_row"], "sku", f"repeats row {seen[key]}"))
            bad.add(row["_row"])
            continue
        seen[key] = row["_row"]
        product = (row["product_name"], row["category"].lower(), row.get("gender"))
        first = styles.setdefault(row["style_code"].lower(), product)
        if first != product:
            result.errors.append(RowError(
                row["_row"], "style_code",
                "has a different product name, category or gender from an earlier row of the same style",
            ))
            bad.add(row["_row"])
    drop_rows(result, bad)


def check_order_file(result: CheckedFile) -> None:
    """Each order's rows agree on its date, type and customer, and an SKU appears once per order."""
    orders: dict[tuple, tuple] = {}
    items: dict[tuple, int] = {}
    bad: set[int] = set()
    for row in result.rows:
        order_key = (row["marketplace"], row["order_id"].lower())
        details = (row["order_date"], row["order_type"], row.get("customer_id"))
        if orders.setdefault(order_key, details) != details:
            result.errors.append(RowError(
                row["_row"], "order_id",
                "has a different date, type or customer from an earlier row of the same order",
            ))
            bad.add(row["_row"])
            continue
        item_key = (*order_key, row["sku"].lower())
        if item_key in items:
            result.errors.append(RowError(row["_row"], "sku", f"repeats row {items[item_key]} in the same order"))
            bad.add(row["_row"])
            continue
        items[item_key] = row["_row"]
    drop_rows(result, bad)
