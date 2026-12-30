"""A small in-memory cache for results that take seconds to work out (forecasts, churn models).

Each result is kept under a key that changes whenever the data it came from changes, so a cached
result is never stale. Only the most recent results are kept.

If several requests need the same missing result at the same time, it is worked out once: the
first request computes it and the others wait for that answer. Without this, ten people opening
a page together after an import would each train the same models, ten times the work.
"""

import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable
from typing import Any


class ResultCache:
    def __init__(self, size: int) -> None:
        self.size = size
        self._results: OrderedDict = OrderedDict()
        self._lock = threading.Lock()
        self._working: dict[Hashable, threading.Lock] = {}

    def get(self, key: Hashable, compute: Callable[[], Any]) -> Any:
        with self._lock:
            if key in self._results:
                self._results.move_to_end(key)
                return self._results[key]
            working = self._working.setdefault(key, threading.Lock())
        with working:
            # Another request may have finished it while this one waited.
            with self._lock:
                if key in self._results:
                    self._results.move_to_end(key)
                    return self._results[key]
            try:
                value = compute()
                with self._lock:
                    self._results[key] = value
                    if len(self._results) > self.size:
                        self._results.popitem(last=False)
                return value
            finally:
                with self._lock:
                    self._working.pop(key, None)

    def __contains__(self, key: Hashable) -> bool:
        with self._lock:
            return key in self._results

    def clear(self) -> None:
        with self._lock:
            self._results.clear()
