# Load test: 50,000 orders

Phase 10, step 2. Run on 30 December 2026 in the development sandbox: 2 CPU cores, the backend
as one process, PostgreSQL 16 on the same machine. A hosted server will give different numbers;
run the test there again after deployment (see the end).

## The data

**SYNTHETIC DEMO DATA**, made by the same generator as the demo, ten times bigger:

```
backend\.venv\Scripts\python.exe data\generator\generate.py --orders 50000 --customers 10000 --out data\load
```

| | Demo | Load test |
|---|---:|---:|
| Orders | 5,000 | 50,000 |
| Order items | 7,031 | 67,811 |
| Customers | 1,000 | 10,000 |
| Expenses (fees, shipping, ads) | 16,961 | 169,611 |
| Products (styles) | 100 | 100 |
| Rows in total | 196,445 | 472,073 |

The demo files in `data/synthetic` are unchanged byte for byte: the generator only uses the new
options when they are given. Stock levels grow with the order count, otherwise the products sell
out and orders end up with no items (the generator's own checks caught this).

`data/load` is not committed: the generator puts a `.gitignore` in any folder other than
`data/synthetic`. Anyone can make it again with the command above (about 20 seconds).

## Results

Seconds until the whole answer arrived. "Cold" is the first request after the backend started,
"warm" the second. "10 at once" is ten requests sent together to the same page.

### Before the fixes in this step (50,000 orders)

| Page | Cold | Warm |
|---|---:|---:|
| Customer segments | 7.32 | 6.65 |
| Advice, opened first after a restart | 28.3 | 2.8 |
| Product forecast, business with 6 days of data | error 500 | error 500 |

### After the fixes (50,000 orders)

| Page | Cold | Warm | 10 at once: median | 10 at once: slowest |
|---|---:|---:|---:|---:|
| Overview / Sales | 1.99 | 1.86 | 7.22 | 9.56 |
| Products | 0.51 | 0.50 | 1.94 | 2.60 |
| Categories | 0.80 | 0.79 | 3.56 | 4.91 |
| Pricing | 1.13 | 1.08 | 6.39 | 8.53 |
| Customer segments | 1.57 | 1.45 | 11.60 | 15.35 |
| Churn risk | 9.61 | 0.67 | 4.83 | 6.47 |
| Demand forecast | 2.60 | 0.20 | 0.75 | 1.00 |
| Product forecast | 10 to 17.5 | 0.74 | 3.80 | 4.64 |
| Stock and reorder | 0.88 | 0.90 | 4.16 | 6.10 |
| Advice | 2.45 * | 2.46 | 13.99 | 19.98 |
| Marketplaces | 0.05 | 0.05 | 0.18 | 0.25 |
| Export: products CSV | 0.51 | 0.51 | 1.93 | 2.60 |
| Export: stock Excel | 0.75 | 0.75 | 4.70 | 6.21 |
| Export: advice PDF | 2.59 | 2.70 | 14.49 | 19.76 |

\* After the forecasts and churn model are trained. Opened first after a restart, Advice trains
them itself: 28 seconds alone, 42 seconds for ten people at once (it was going to be 10 × 28).

With the 5,000-order demo every page answers in under 1.2 seconds warm; the slowest cold page is
the product forecast at 4 seconds.

## What was changed

1. **Customer segments, 6.6 s to 1.5 s.** 5.5 of the 6.6 seconds were the K-Means silhouette
   score, which compares every customer with every other one (9,400 customers, five times).
   Above 3,000 customers it is now measured on a fixed random sample of 3,000. On this data the
   sampled scores differ from the full ones by at most 0.009 and choose the same number of
   groups. Smaller businesses (the demo has 942 customers) are not affected.
2. **Slow models are trained once, even when many people ask together.** The forecast and churn
   caches now let the first request do the work while the others wait for its answer
   (`app/ml/cache.py`). Before, every request that found the cache empty trained the same
   models again.
3. **Models are trained right after an import.** Once a file is saved, the backend trains the
   product forecast, demand forecast and churn model in the background, so the first person to
   open those pages or Advice does not wait. Previews do not do this.
4. **The browser waits up to 60 seconds** for a report or export (it was 20 and 30). A first
   visit that does train models on 50,000 orders now finishes instead of showing an error.
5. **Bug: Product forecast failed with less than a week of data.** It now says there is nothing
   to forecast yet, like a business with no orders. Found while testing the warm-up on a small
   business.
6. **Bug: the demo loader could touch another business.** Its checks and `--replace` deletes
   did not name the business. An owner of two businesses who reloaded the demo into one would
   also have deleted the demo data of the other (the security rules stop it reaching other
   people's businesses, not your own). Every query now names the business; tested with two.

All 54 sales, product, category and pricing reports were compared before and after these
changes, on both businesses and for every period and a marketplace filter: identical.

Tried and dropped: limiting the refunds and expenses sums to the period's order items did not
make the Sales page faster (the 90-day window still has 22,000 items), so the query was left as
it was.

## What the numbers mean

- One person at a time: every page answers in 2.5 seconds or less with 50,000 orders, once the
  models are trained.
- Ten at once on two cores: the work queues up. The Sales page needs about 18 CPU-seconds for
  ten people, so about 9 seconds on two cores. Nothing is stuck; it is the machine's limit.
- For deployment: run the backend with one worker per CPU core (`uvicorn ... --workers 2`), and
  give the database at least 2 cores. Each worker keeps its own model cache and trains the models
  once.
- If many people per business open the same page together, the next step is caching whole
  reports by the business's latest import. Not needed for a team of a few people.

## How to run it

1. Make the data (command above), create a business on the dashboard (for example
   "Load Test Shop"), and load it:

   ```
   cd backend
   .\.venv\Scripts\python.exe -m scripts.load_demo_data "Load Test Shop" --data ..\data\load
   ```

2. Restart the backend, sign in, open the business, and copy the login token: DevTools >
   Network > any `/api/v1` request > Request headers > Authorization, the part after "Bearer ".
   Copy the business ID from the `organization_id=` part of the same request.
3. Run:

   ```
   .\.venv\Scripts\python.exe -m scripts.load_test --token <token> --business <id> --users 10
   ```

The token expires after about an hour. Delete the business from the database afterwards if you
do not want it, or keep it only on a development database: it holds no real data.
