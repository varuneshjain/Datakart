"""The marketplace access notes cover every marketplace and never claim a live connection."""

from app.marketplaces.access import ACCESS, CHECKED

MARKETPLACES = {"amazon", "flipkart", "meesho", "myntra", "blinkit", "zepto"}  # migration 0002


def test_every_marketplace_has_access_notes_with_sources() -> None:
    assert set(ACCESS) == MARKETPLACES
    for name, notes in ACCESS.items():
        assert notes["gate"] in {"self_serve", "partner_gated", "portal_or_email"}, name
        assert notes["summary"] and notes["needs"], name
        assert notes["sources"] and all(url.startswith("https://") for _, url in notes["sources"]), name


def test_only_official_documentation_backs_a_self_serve_claim() -> None:
    for name, notes in ACCESS.items():
        if notes["gate"] == "self_serve":
            assert notes["official"], name


def test_the_check_date_is_recorded() -> None:
    assert len(CHECKED) == 10 and CHECKED.startswith("20")
