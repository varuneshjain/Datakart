"""Time every report page's API on one business, the first time (cold) and again (warm).

    .venv\\Scripts\\python.exe -m scripts.load_test --token <login token> --business <id>

The backend must be running (default http://127.0.0.1:8500). Get a login token from the
browser: DevTools > Network > any /api/v1 request > Request headers > Authorization, without
"Bearer ". Restart the backend before a run to measure the cold times.

--users 10 also sends that many requests at the same time to each page, like 10 people
opening it together, and reports the slowest answer.
"""

import argparse
import statistics
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

PAGES = [
    ("Overview / Sales", "/api/v1/analytics/sales?period=90d"),
    ("Products", "/api/v1/analytics/products?period=90d"),
    ("Categories", "/api/v1/analytics/categories?period=90d"),
    ("Pricing", "/api/v1/analytics/pricing?period=90d"),
    ("Customer segments", "/api/v1/customers/segments"),
    ("Churn risk", "/api/v1/customers/churn"),
    ("Demand forecast", "/api/v1/forecasts/demand"),
    ("Product forecast", "/api/v1/forecasts/products"),
    ("Stock and reorder", "/api/v1/inventory"),
    ("Advice", "/api/v1/recommendations"),
    ("Marketplaces", "/api/v1/marketplaces"),
    ("Export: products CSV", "/api/v1/exports/products?format=csv&period=90d"),
    ("Export: stock Excel", "/api/v1/exports/stock?format=xlsx"),
    ("Export: advice PDF", "/api/v1/exports/advice?format=pdf"),
]


def timed(url: str, token: str) -> tuple[float, int]:
    """Seconds until the whole answer has arrived, and the HTTP status."""
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            response.read()
            status = response.status
    except urllib.error.HTTPError as error:
        status = error.code
    return time.perf_counter() - start, status


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--token", required=True, help="login token, without 'Bearer '")
    parser.add_argument("--business", required=True, help="the business (organization) ID")
    parser.add_argument("--backend", default="http://127.0.0.1:8500")
    parser.add_argument("--users", type=int, default=0, help="also send this many requests at once")
    args = parser.parse_args()

    print(f"{'Page':<24}{'cold s':>8}{'warm s':>8}" + (f"{'slowest of ' + str(args.users):>16}" if args.users else ""))
    for name, path in PAGES:
        url = args.backend + path + ("&" if "?" in path else "?") + f"organization_id={args.business}"
        cold, status = timed(url, args.token)
        if status != 200:
            print(f"{name:<24}  failed with {status}")
            continue
        warm, _ = timed(url, args.token)
        line = f"{name:<24}{cold:>8.2f}{warm:>8.2f}"
        if args.users:
            with ThreadPoolExecutor(args.users) as pool:
                results = list(pool.map(lambda _: timed(url, args.token), range(args.users)))
            failed = sum(1 for _, s in results if s != 200)
            line += f"{max(t for t, _ in results):>16.2f}  median {statistics.median(t for t, _ in results):.2f}"
            line += f"  ({failed} failed)" if failed else ""
        print(line)

if __name__ == "__main__":
    main()
