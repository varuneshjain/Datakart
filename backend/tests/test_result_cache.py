"""The model cache: a missing result is worked out once, however many requests need it."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest

from app.api.v1 import analytics
from app.ml.cache import ResultCache


def test_ten_requests_at_once_compute_once() -> None:
    cache, calls = ResultCache(size=4), []

    def slow():
        calls.append(1)
        time.sleep(0.2)
        return "forecast"

    with ThreadPoolExecutor(10) as pool:
        answers = list(pool.map(lambda _: cache.get("org-1", slow), range(10)))
    assert answers == ["forecast"] * 10
    assert len(calls) == 1


def test_different_businesses_do_not_wait_for_each_other() -> None:
    cache = ResultCache(size=4)
    started = time.perf_counter()
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(lambda key: cache.get(key, lambda: time.sleep(0.3)), ["a", "b", "c"]))
    assert time.perf_counter() - started < 0.8  # about 0.3 together, not 0.9 one after another


def test_only_the_most_recent_results_are_kept() -> None:
    cache = ResultCache(size=2)
    for key in ("a", "b", "c"):
        cache.get(key, lambda key=key: key.upper())
    assert "a" not in cache and "b" in cache and "c" in cache
    cache.get("b", lambda: "never called")  # b is now the most recent
    cache.get("d", lambda: "D")
    assert "c" not in cache and "b" in cache


def test_a_failure_is_not_kept() -> None:
    cache = ResultCache(size=2)

    def broken():
        raise ValueError("training failed")

    with pytest.raises(ValueError):
        cache.get("a", broken)
    assert "a" not in cache
    assert cache.get("a", lambda: "works now") == "works now"


def test_waiting_requests_get_the_first_answer() -> None:
    cache, gate, calls = ResultCache(size=2), threading.Event(), []

    def first():
        calls.append("first")
        gate.wait(2)
        return 1

    with ThreadPoolExecutor(2) as pool:
        one = pool.submit(cache.get, "k", first)
        time.sleep(0.05)
        two = pool.submit(cache.get, "k", lambda: calls.append("second") or 2)
        time.sleep(0.05)
        gate.set()
        assert (one.result(), two.result()) == (1, 1)
    assert calls == ["first"]


def test_warm_up_failure_only_logs(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    def no_database(user_id):
        raise RuntimeError("database not reachable")

    monkeypatch.setattr(analytics, "user_session", no_database)
    analytics.warm_up(uuid4(), uuid4())  # does not raise
    assert "Warming up the models failed" in caplog.text


def test_less_than_a_week_of_data_gives_no_product_forecast(monkeypatch: pytest.MonkeyPatch) -> None:
    # Found by the load test: six days of orders made the Product forecast page fail.
    from datetime import date

    import pandas as pd

    monkeypatch.setattr(analytics, "data_range", lambda session, org: (date(2026, 10, 15), date(2026, 10, 20)))
    data = {"units": pd.DataFrame({"style_code": ["A"], "day": [pd.Timestamp("2026-10-15")], "units": [2]})}
    assert analytics.product_forecast_report(None, uuid4(), data) == {"forecast": None}
