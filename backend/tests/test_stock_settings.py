"""Saved stock settings: limits, defaults, and values tried on a page for one view."""

from datetime import datetime, timezone
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.api.v1.stock_settings import StockSettingsInput
from app.exports.tables import SETTINGS_SOURCE
from app.ml import inventory


class Result:
    def __init__(self, row):
        self.row = row

    def mappings(self):
        return self

    def first(self):
        return self.row


class Session:
    """Answers the saved-settings query with one row, or none."""

    def __init__(self, row=None):
        self.row = row

    def execute(self, statement, values):
        return Result(self.row)


SAVED_ROW = {"lead_time_days": Decimal("21.0"), "lead_time_sd_days": Decimal("6.5"),
             "service_level": Decimal("97.5"), "overstock_days": 120,
             "updated_at": datetime(2026, 12, 30, 5, 0, tzinfo=timezone.utc), "updated_by": "Varunesh"}


def test_limits_match_the_database() -> None:
    good = {"lead_time_days": 21, "lead_time_sd_days": 0, "service_level": 99.9, "overstock_days": 30}
    assert StockSettingsInput(**good).service_level == 99.9
    for key, bad in (("lead_time_days", 0.5), ("lead_time_days", 181), ("lead_time_sd_days", -1),
                     ("service_level", 79.9), ("service_level", 100), ("overstock_days", 29),
                     ("overstock_days", 366)):
        with pytest.raises(ValidationError):
            StockSettingsInput(**{**good, key: bad})


def test_without_saved_settings_the_defaults_are_used() -> None:
    settings, note = inventory.choose_settings(Session(), "org")
    assert settings == inventory.Settings(14, 4, 95.0, 90)
    assert note == {"source": "default", "changed_here": False}


def test_saved_settings_are_used_as_numbers() -> None:
    settings, saved = inventory.saved_settings(Session(SAVED_ROW), "org")
    assert settings == inventory.Settings(21.0, 6.5, 97.5, 120)
    assert isinstance(settings.lead_time_days, float) and isinstance(settings.overstock_days, int)
    assert saved == {"updated_at": "2026-12-30T05:00:00+00:00", "updated_by": "Varunesh"}


def test_a_value_tried_on_the_page_replaces_only_that_value() -> None:
    settings, note = inventory.choose_settings(Session(SAVED_ROW), "org", lead_time_days=30,
                                               lead_time_sd_days=None, service_level=None, overstock_days=None)
    assert settings == inventory.Settings(30, 6.5, 97.5, 120)
    assert note == {"source": "saved", "changed_here": True}


def test_trying_the_saved_value_is_not_a_change() -> None:
    _, note = inventory.choose_settings(Session(SAVED_ROW), "org", lead_time_days=21.0)
    assert note["changed_here"] is False


def test_higher_service_level_means_more_safety_stock() -> None:
    assert inventory.Settings(service_level=97.5).z > inventory.Settings().z
    assert inventory.Settings().z == pytest.approx(1.645, abs=0.001)


def test_every_settings_source_has_an_export_note() -> None:
    for source in ("saved", "default"):
        for changed in (False, True):
            assert SETTINGS_SOURCE[(source, changed)]
