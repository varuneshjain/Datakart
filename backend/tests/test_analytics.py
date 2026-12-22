from datetime import date, datetime, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.analytics.sales import Filters, months_between, summary
from app.core.auth import User, get_current_user
from app.main import app

ORG = UUID("00000000-0000-0000-0000-000000000001")
ZERO = {key: 0 for key in ("gross_sales", "refunds", "net_sales", "gst", "orders", "units",
                           "returned_units", "delivered_units", "cancelled_units", "rto_units")}


def test_period_uses_indian_midnight() -> None:
    params = Filters(ORG, date(2026, 10, 1), date(2026, 10, 31)).params()

    assert params["starts"] == datetime(2026, 9, 30, 18, 30, tzinfo=timezone.utc)
    assert params["ends"] == datetime(2026, 10, 31, 18, 30, tzinfo=timezone.utc)


def test_previous_period_has_the_same_length() -> None:
    previous = Filters(ORG, date(2026, 3, 1), date(2026, 3, 31)).previous()

    assert (previous.start, previous.end) == (date(2026, 1, 29), date(2026, 2, 28))


def test_months_cross_the_year_end() -> None:
    months = months_between(date(2025, 11, 15), date(2026, 2, 3))

    assert months == [date(2025, 11, 1), date(2025, 12, 1), date(2026, 1, 1), date(2026, 2, 1)]


def test_summary_without_sales_has_no_averages() -> None:
    result = summary(ZERO)

    assert result["net_sales"] == 0
    assert result["average_order_value"] is None
    assert result["return_rate"] is None


def test_summary_calculations() -> None:
    row = {**ZERO, "gross_sales": "10500.00", "refunds": "1050.00", "net_sales": "9450.00",
           "gst": "450.00", "orders": 3, "units": 4, "returned_units": 1, "delivered_units": 3}

    result = summary(row)

    assert result["net_sales_excl_gst"] == 9000.00
    assert result["average_order_value"] == 3500.00
    assert result["return_rate"] == 33.3


@pytest.fixture
def signed_in():
    app.dependency_overrides[get_current_user] = lambda: User(id=uuid4())
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_sales_needs_sign_in() -> None:
    response = TestClient(app).get("/api/v1/analytics/sales", params={"organization_id": str(ORG)})

    assert response.status_code == 401


@pytest.mark.parametrize(
    ("params", "message"),
    [
        ({"start": "2026-10-31", "end": "2026-10-01"}, "The end date is before the start date."),
        ({"start": "2026-10-01"}, "Give both a start and an end date, or neither."),
        ({"start": "2020-01-01", "end": "2026-01-01"}, "Choose a period of 3 years or less."),
        ({"start": "2026-10-01", "end": "2026-10-31", "period": "30d"},
         "Give either dates or a quick period, not both."),
    ],
)
def test_sales_rejects_bad_periods(signed_in, params, message) -> None:
    response = signed_in.get("/api/v1/analytics/sales", params={"organization_id": str(ORG), **params})

    assert response.status_code == 400
    assert response.json()["message"] == message


def test_sales_rejects_a_strange_marketplace(signed_in) -> None:
    response = signed_in.get(
        "/api/v1/analytics/sales", params={"organization_id": str(ORG), "marketplace": "x'; drop"}
    )

    assert response.status_code == 422

