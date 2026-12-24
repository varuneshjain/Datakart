from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from app.analytics.customers import frequency_score, kmeans_comparison, monetary_scores, recency_score, segment
from app.analytics.sales import EMPTY, Filters, months_between, summary
from app.core.auth import User, get_current_user
from app.main import app

ORG = UUID("00000000-0000-0000-0000-000000000001")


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
    result = summary(EMPTY)

    assert result["net_sales"] == 0
    assert result["average_order_value"] is None
    assert result["return_rate"] is None
    assert result["profit_margin"] is None
    assert result["cancellation_rate"] is None


def test_worked_example_from_the_plan() -> None:
    """Section 6 of the plan: ₹1,199 at 5% GST, cost ₹450, fees ₹288.83."""
    gst = Decimal(1199) * 5 / 105
    row = {**EMPTY, "total_revenue": "1199.00", "gst": gst, "product_cost": "450.00",
           "costed_net_sales": Decimal(1199) - gst, "item_expenses": "288.83", "consumer_revenue": "1199.00",
           "total_orders": 1, "consumer_orders": 1, "consumer_orders_kept": 1, "units_sold": 1,
           "delivered_units": 1, "shipped_units": 1}

    result = summary(row)

    assert result["gst"] == 57.10
    assert result["net_sales"] == 1141.90
    assert result["gross_profit"] == 691.90
    assert result["net_profit"] == 403.07
    assert result["profit_margin"] == 35.3
    assert result["average_order_value"] == 1199.00


def test_profit_is_hidden_where_costs_cannot_be_assigned() -> None:
    row = {**EMPTY, "total_revenue": "1000", "costed_net_sales": "1000", "product_cost": "400"}

    result = summary(row, None)

    assert result["gross_profit"] == 600.00
    assert result["net_profit"] is None


def test_rates_use_the_plan_definitions() -> None:
    row = {**EMPTY, "consumer_orders": 20, "consumer_orders_kept": 19, "shipped_units": 50, "rto_units": 2,
           "delivered_units": 40, "returned_units": 5}

    result = summary(row)

    assert result["cancellation_rate"] == 5.0
    assert result["rto_rate"] == 4.0
    assert result["return_rate"] == 12.5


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



def test_percentiles_share_ties_and_flip_for_lower_is_better() -> None:
    from app.analytics.products import percentiles

    values = {"a": 10.0, "b": 20.0, "c": 20.0, "d": 40.0}

    assert percentiles(values) == {"a": 0.0, "b": 50.0, "c": 50.0, "d": 100.0}
    assert percentiles(values, higher_is_better=False)["a"] == 100.0
    assert percentiles({"only": 5.0}) == {"only": 100.0}


def test_score_leaves_out_missing_parts_and_unsold_products() -> None:
    from app.analytics.products import scores

    products = [
        {"style_code": "A", "total_orders": 5, "net_sales": 100.0, "gross_margin": 40.0, "growth": None,
         "return_rate": 10.0},
        {"style_code": "B", "total_orders": 3, "net_sales": 50.0, "gross_margin": 20.0, "growth": 5.0,
         "return_rate": 30.0},
        {"style_code": "C", "total_orders": 0, "net_sales": 0.0, "gross_margin": None, "growth": None,
         "return_rate": None},
    ]

    scores(products, {"net_sales": 40, "gross_margin": 30, "growth": 15, "return_rate": 15})

    assert products[0]["score"] == 100.0 and products[0]["score_parts"] == 3
    assert products[1]["score_parts"] == 4
    assert products[2]["score"] is None


def test_products_need_a_score_weight(signed_in) -> None:
    response = signed_in.get("/api/v1/analytics/products", params={
        "organization_id": str(ORG), "weight_net_sales": 0, "weight_gross_margin": 0,
        "weight_growth": 0, "weight_return_rate": 0})

    assert response.status_code == 400
    assert response.json()["message"] == "Give at least one score weight above 0."


def test_product_page_needs_sign_in() -> None:
    response = TestClient(app).get("/api/v1/analytics/products/MM-JKT-004", params={"organization_id": str(ORG)})

    assert response.status_code == 401


def test_product_page_rejects_a_strange_style_code(signed_in) -> None:
    response = signed_in.get("/api/v1/analytics/products/x'%3B drop", params={"organization_id": str(ORG)})

    assert response.status_code == 422


def test_product_page_needs_one_weight(signed_in) -> None:
    zero = {f"weight_{name}": 0 for name in ("net_sales", "gross_margin", "growth", "return_rate")}

    response = signed_in.get("/api/v1/analytics/products/MM-JKT-004", params={"organization_id": str(ORG), **zero})

    assert response.status_code == 400
    assert response.json()["message"] == "Give at least one score weight above 0."


# ------------------------------------------------------------ customer segments

@pytest.mark.parametrize(("days", "score"), [(0, 5), (30, 5), (31, 4), (60, 4), (120, 3), (240, 2), (241, 1)])
def test_recency_score_edges(days, score) -> None:
    assert recency_score(days) == score


@pytest.mark.parametrize(("orders", "score"), [(0, 1), (1, 1), (2, 2), (3, 3), (4, 3), (5, 4), (7, 4), (8, 5)])
def test_frequency_score_edges(orders, score) -> None:
    assert frequency_score(orders) == score


def test_monetary_scores_split_into_fifths_and_ties_share() -> None:
    assert monetary_scores([10, 20, 30, 40, 50]) == [1, 2, 3, 4, 5]
    assert monetary_scores([5, 5, 5, 5, 100]) == [4, 4, 4, 4, 5]


@pytest.mark.parametrize(("r", "f", "name"), [
    (5, 5, "Champions"), (4, 4, "Champions"), (3, 5, "Loyal"), (5, 3, "Loyal"),
    (5, 1, "Promising"), (3, 2, "Promising"), (2, 5, "At risk"), (1, 3, "At risk"), (2, 2, "Hibernating"),
])
def test_segment_rules(r, f, name) -> None:
    assert segment(r, f) == name


def test_kmeans_needs_enough_customers() -> None:
    few = [{"recency_days": 1, "orders_365": 1, "net_sales_365": 100.0, "segment": "Promising"}] * 10

    assert kmeans_comparison(few) is None


def test_segments_need_sign_in() -> None:
    response = TestClient(app).get("/api/v1/customers/segments", params={"organization_id": str(ORG)})

    assert response.status_code == 401
