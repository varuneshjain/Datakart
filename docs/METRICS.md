# How DataKart calculates its numbers

These follow section 6 of [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).
The SQL is in `backend/app/analytics/sales.py`.
`backend/scripts/cross_check_sales.py` recalculates every number with Pandas from the demo
CSV files, checks the plan's worked example, and fails if anything differs.

## Rules used everywhere

- **Dates are Indian Standard Time.** An order belongs to the day it was placed in India.
- **Returns, RTO and costs tied to an order count in the period of that order.** If a September
  order is returned in October, September's net sales go down. A month always describes the same orders.
- **Costs not tied to an order** (advertising, other costs) count on the day they were incurred.
- **Selling prices include GST,** as they do on Indian marketplaces.
- **Blinkit and Zepto purchase orders** count towards revenue, net sales, units and profit, but not
  towards average order value or the cancellation rate.
- **Nothing to divide by** gives "Not available", never 0% or infinity.

## The numbers

| Number | How it is calculated |
|---|---|
| Total revenue | Selling price × quantity, GST included, for every item that is not cancelled |
| Customer returns | Money refunded for items customers sent back |
| RTO | Value of items that came back before delivery |
| GST | For each sold item: (its value − refund) × rate ÷ (100 + rate), using the rate stored on the item |
| Net sales | Total revenue − customer returns − RTO − GST |
| Product cost | Units kept by customers × the product cost in force on the order date |
| Gross profit | Net sales − product cost |
| Costs | Commission, shipping both ways, platform fees, advertising, damaged-return write-offs and other recorded costs |
| Net profit | Gross profit − costs |
| Profit margin | Net profit ÷ net sales |
| Total orders | Every order placed, including cancelled ones |
| Units sold | Units not cancelled, returned or RTO |
| Average order value | Revenue of customer orders ÷ customer orders not fully cancelled |
| Return rate | Returned units ÷ delivered units (delivered includes those later returned) |
| RTO rate | RTO units ÷ shipped units |
| Cancellation rate | Fully cancelled customer orders ÷ customer orders placed |
| Sales growth | Net sales ÷ net sales of the previous period of the same length − 1 |
| Stock turnover | Product cost of units sold ÷ average daily stock at cost, scaled to a year |

### Worked example (a test)

| Step | ₹ |
|---|---|
| Listed price 1,499 − discount 300 = total revenue | 1,199.00 |
| GST included at 5% | 57.10 |
| **Net sales** | **1,141.90** |
| Product cost | 450.00 |
| **Gross profit** | **691.90** |
| Commission 203.83 + shipping 70.00 + fixed fee 15.00 | 288.83 |
| **Net profit** | **403.07** |
| **Profit margin** | **35.3%** |

## Where some numbers are not shown

- **By category and by product:** only gross profit and gross margin. Advertising and marketplace costs
  are not split by category, so a net profit there would be invented.
- **By marketplace:** costs that belong to no marketplace are listed separately and left out.
- **Stock turnover with a marketplace filter:** not shown, because stock is shared by all marketplaces.
- **Missing product costs:** profit is calculated only for sales whose cost is known, and the page says
  what share of net sales that is.

## Products and categories

Every product in the catalogue is listed, also those with no sales, so the product and category
totals add up to the overview totals (apart from paise lost to rounding).

| Number | How it is calculated |
|---|---|
| Growth | Net sales ÷ net sales of the previous period of the same length − 1. Not available with no earlier sales |
| Stock | Units on hand on the last stock day on or before the period's end, all sizes and colours together |
| Days of cover | Stock ÷ units sold per day in the period. Not available with no sales |
| Share of net sales | A category's net sales ÷ net sales of all categories |

### Product score (0–100)

Each part is the product's percentile among the products that sold in the period, ties sharing
their average rank. A return rate counts the other way round: the lowest gets 100.

| Part | Default weight |
|---|---|
| Net sales | 40 |
| Gross margin | 30 |
| Growth | 15 |
| Return rate | 15 |

Score = the parts × their weights ÷ the weights used. A part the product has no value for (no earlier
sales, nothing delivered yet) is left out, and the page says how many parts were used. Products with no
sales have no score. People can change the weights on the page.

### The four lists (10 products each)

| List | Rule |
|---|---|
| Best sellers | Highest net sales |
| Slow movers | Stock left, and either no sales or more than 90 days of cover. No sales first, then most days of cover |
| High margin | Highest gross margin, among products with at least 10 units sold |
| High return | Highest return rate, among products with at least 20 delivered units |

The minimums keep a product with two sales from topping a list by chance.

On the Categories page the same idea applies: "Best gross margin" needs 10+ units sold and "Most returned"
needs 20+ delivered units. "Fastest growing" needs sales in the period before.

### One product's page

| Number | How it is calculated |
|---|---|
| Order costs | Commission, shipping, platform fees, return shipping and damaged-return write-offs tied to this product's own order items |
| After order costs | Gross profit − order costs. Advertising and costs not tied to an order are not split by product, so the page shows this instead of net profit |
| Units in stock | Stock of all sizes and colours on the last count on or before the period's end |
| Days of cover | Units in stock ÷ units sold per day in the period |
| Score and rank | The same score as on the Products page, with the default weights, ranked among all products that sold |

Sizes and colours use the same numbers per variant. Their cost is the one in force on the period's last day.

## Customers

Only customer orders count; Blinkit and Zepto purchase orders have no customer. An order counts if at least
one of its items was not cancelled or sent back (RTO). Customers are looked at on one **reference day**:
the last day with data, unless another day is chosen.

| Score | 5 | 4 | 3 | 2 | 1 |
|---|---|---|---|---|---|
| **R**ecency: days since the last order | 0–30 | 31–60 | 61–120 | 121–240 | more than 240 |
| **F**requency: orders in the last 365 days | 8 or more | 5–7 | 3–4 | 2 | 0–1 |
| **M**onetary: net sales in the last 365 days | top fifth | next fifth | middle fifth | next fifth | bottom fifth |

Equal net sales share the higher monetary score.

| Segment | Rule | Meaning |
|---|---|---|
| Champions | R 4–5 and F 4–5 | Bought recently and often |
| Loyal | R 3–5 and F 3–5, not Champions | Buy regularly |
| Promising | R 3–5 and F 1–2 | Bought recently, not often yet |
| At risk | R 1–2 and F 3–5 | Used to buy often, not lately |
| Hibernating | R 1–2 and F 1–2 | Bought rarely, long ago |

The segments use R and F only, so every customer lands in exactly one segment and the reason is easy to see.
M is shown for each customer and used by K-Means.

**K-Means (comparison only).** Features: log of recency, frequency and net sales, scaled. 2 to 6 clusters
are tried. Stability: the clusters are found again on five 80% samples and compared (adjusted Rand index).
The chosen count has the best silhouette score among those with stability 0.8 or more. Clusters are numbered
by average net sales, largest first, and are not named, because K-Means gives no guaranteed meaning.
It needs at least 50 customers.

## Churn snapshots

**Churn:** a customer with at least one earlier order who places no order in the next 90 days.

A **snapshot** looks at every customer on one month's last day S. Its features use only what was known on S:

| Feature | Meaning |
|---|---|
| recency_days, tenure_days | Days since the last and the first order |
| orders_30, orders_90, orders_365, orders_ever | Orders placed in those days up to S |
| spend_90, spend_365, average_order_value_365 | Value of orders placed, GST included, before returns |
| average_days_between_orders | Days from the first order to S ÷ (orders − 1) |
| delivered_units_365, returned_units_365, return_rate_365 | Units delivered on or before S, and returns received on or before S |

An item's final status (returned, cancelled, RTO) is not even loaded, because on S it was often not known yet.
Orders are counted as placed, because a cancellation is only known later.

**Which snapshots:** month ends with at least 180 days of data before them and 90 days after.
The last one is the **test** snapshot. The **training** snapshots are those whose 90 days end before the test
day, so no training outcome overlaps the test. For the demo data: training 30/11/2025 to 31/05/2026,
test 31/08/2026, as in the plan. The snapshot on the last day of data has no label yet; the model will score it.

**Leakage test:** every snapshot is built twice, once with all data and once with everything after S deleted.
The features must be the same. `scripts/check_snapshots.py` runs this on the real database.

## Churn model

- **Models:** logistic regression and random forest, trained on the training snapshots, both compared with a
  **simple rule**: the churn rate of training customers with similar days since their last order
  (bands: 0–30, 31–60, 61–90, 91–180, 181–365, over 365 days).
- **Features used:** days since the last and the first order, orders in the last 90 days and the last year,
  average order value, return rate, and the marketplace. The other snapshot features repeat these and only
  made the model's weights cancel out.
- **Metrics on the test snapshot:** PR-AUC, ROC-AUC, Brier score and top-decile lift (churn rate among the 10%
  most at risk ÷ the overall churn rate).
- **Choice:** logistic regression is kept unless random forest's PR-AUC is at least 0.02 higher and its Brier
  score is not worse.
- **Display gate:** the model is shown only if it beats the simple rule (PR-AUC by 0.01, and ROC-AUC) and the test
  snapshot has at least 100 customers who churned and 100 who stayed. Otherwise the page shows a risk level from
  days since the last order only (high after 120 days, medium after 60), labelled "Simple rule, not the model".
- **Risk levels:** high from 70% churn risk, medium from 40%.
- **Reasons:** for each medium or high risk customer, up to three features that raise the risk most: how much the
  risk (in log-odds) would fall if that one feature had the typical training value.
- **Who is listed:** customers who ordered in the last year. Those with no order for over a year are counted but
  left out.
- **Report:** `scripts/churn_report.py "Business name" --save` writes [CHURN_EVALUATION.md](CHURN_EVALUATION.md).

## Demand forecast

- **Demand:** units, or order value (₹, GST included, before returns), of customer orders per IST day.
  Cancelled items are left out. Blinkit and Zepto purchase orders are left out because they are bulk and
  irregular. Returns do not reduce demand: the customer still wanted the item.
- **Series:** the whole business and each category, daily, for the next 30 days. Days with no orders count as 0.
  Stockout days are not removed at this level, because one variant out of stock does not stop a whole category
  selling; they are handled for products (below).
- **Models:** baselines are the 28-day average and the same day last week. Candidates are exponential smoothing
  with a damped trend (fitted on the last year; a weekly pattern is added only if a Kruskal-Wallis test over the
  last 16 weeks finds one at p < 0.01) and TSB, which smooths the chance of a sale and its size separately.
  The plan's cross-product gradient-boosting model needs many series, so it is used for products only.
- **Rolling backtests:** up to 12 start days, 14 days apart, the latest 30 days before the last day with data.
  Each model sees only the days before each start day, and needs at least 180 of them. With fewer than 6
  backtests, no model is tested and the page shows the 28-day average, labelled "untested".
- **Metrics:** WAPE = Σ|actual − forecast| ÷ Σ actual over all backtest days. MASE = average daily error ÷ the
  average |day − same day a week earlier| in the history before the start (lower is better; above 1 is normal for
  30 days ahead). 30-day total off by = |forecast 30-day total − actual| ÷ actual, averaged over backtests.
- **Choice:** a candidate is used only if its WAPE is at least 1 percentage point lower than the best baseline's
  and its MASE is lower too. Otherwise the baseline with the lowest WAPE is used.
- **80% range:** the 10th and 90th percentile of the used model's backtest errors, per forecast week. Errors are
  divided by the demand level before each start (the last 28 days' average) and multiplied by today's level, so
  ranges learnt when the business was small still fit after it grew. The range for the 30-day total uses the
  backtests' 30-day total errors, not a sum of daily ranges. The range can sit mostly above the forecast when past
  forecasts were usually too low. Coverage is tested honestly: each backtest from the 5th on is checked against a
  range built only from earlier backtests.
- **Not claimed:** 18 months is less than two yearly cycles, so no yearly season is learnt.
- **Report:** `scripts/forecast_report.py "Business name" --save` writes [FORECAST_EVALUATION.md](FORECAST_EVALUATION.md).

### Products (weekly)

- **Weeks:** 7-day blocks ending on the last day with data, so the latest week is complete. A product's history
  starts at its first sale. Forecast: the next 4 weeks, in units.
- **Who gets a forecast:** at least 26 weeks of history and an average of at least 1 unit a week over the last
  26 weeks, counting only weeks that were not stockouts. Others are labelled "insufficient data" and show that
  average only.
- **Stockout week:** the product's sizes and colours had stock at the end of the day on fewer than 50% of the
  variant-days (from daily stock snapshots). Its sales say little about demand, so it is not scored in backtests,
  and in a model's history it is replaced by the average of the 8 weeks before it. Without stock snapshots,
  no week is a stockout week, and the page says so.
- **Models:** baselines are the 8-week average and last week. Candidates are exponential smoothing with a damped
  trend, TSB, and one gradient-boosting model (scikit-learn's HistGradientBoosting, used instead of XGBoost to
  avoid another dependency) trained across all products on inputs divided by each product's recent level: the last
  4 weeks, the 26-week average, the share of the last 8 weeks with a sale, history length and weeks ahead.
- **Backtests:** up to 12 start weeks, 2 weeks apart; at each, products that qualified then are forecast from
  earlier weeks only (the boosted model is retrained on earlier weeks only). Errors are pooled across products,
  and **one model is chosen for all products** with the same rule as above (WAPE 1 point lower and MASE lower).
  MASE uses the average change from one week to the next.
- **80% range:** the 10th and 90th percentiles of the chosen model's pooled errors for each week ahead, divided by
  each product's level before the start and multiplied by the product's level now; the 4-week range uses pooled
  4-week total errors.

## Stock and reorder

- **Per product (style):** units on hand across all sizes, colours and locations, from the last stock import.
  Stock value uses each variant's latest unit cost.
- **Expected demand d:** the product forecast's next 4 weeks ÷ 28. For products without a forecast (insufficient
  data), the average a week over in-stock weeks of the last 26 ÷ 7.
- **σd:** standard deviation of daily units over the last 182 days, leaving out days when fewer than half of the
  product's sizes and colours had stock.
- **Lead time:** not in the data, so it is a setting: 14 ± 4 days by default (L and σL). Service level 95% by
  default (z = 1.645). These settings can be changed on the page but are not saved yet.
- **Safety stock** = z × √(L × σd² + d² × σL²), rounded up. **Reorder point** = d × L + safety stock, rounded up.
- **Slow sellers** (no forecast): the formula is unreliable, so the reorder point is a minimum stock level of
  2 × d × L, rounded up, at least 1 (0 if nothing sold).
- **Alerts, in order:** out of stock (0 units, d > 0); reorder now (units ≤ reorder point); overstock (more than
  ⌈d × 90⌉ units, so at least one whole unit beyond 90 days of demand; any stock at all when nothing sells; 90 is
  a setting). A product whose stock lasts less than the lead time is also marked "may run out before new stock
  arrives".
- **Suggested order** = reorder point + 28 × d − on hand, rounded up. **Extra units** = on hand − ⌈d × 90⌉, valued at
  the average unit cost of the product's stock.
- **A size or colour sold out:** products that still sell and have stock overall, but at least one active variant
  with 0 units. The product total hides these, so they are counted separately.

## Pricing

For each product (style) in the chosen period and marketplace:

- **Average price:** revenue ÷ units ordered (not cancelled), GST included. **List price:** the variants' MRP,
  weighted the same way. **Discount:** 1 − average price ÷ list price.
- **Profit (before advertising):** net sales − commission − product cost − every other cost tied to the product's
  order items. This is the same number the Products page builds from the same sums (checked to ₹0.01).
- **Break-even price:** the price at which that profit is 0, if every price moved by the same factor and returns,
  RTO, GST and commission kept the same share of the price, while product cost and per-item costs (shipping,
  fees, write-offs) stayed the same:
  break-even = (product cost + other item costs) ÷ units ÷ ((net sales − commission) ÷ revenue).
- **Headroom:** 1 − break-even ÷ average price: how far the price can fall before each unit loses money.
  **Largest discount before a loss:** 1 − break-even ÷ list price.
- **Status:** below break-even (average price under it); thin margin (headroom under 10%); never profitable (GST,
  returns and commission take the whole price); too few sales (under 10 units); cost missing (an item has no
  product cost, so no break-even is shown).
- **Not included:** advertising and other costs not tied to an order item, because they cannot be split by
  product without an assumption. Competitor prices, because there is no source for them.

### Price sensitivity

- **Data:** the 52 weeks up to the last day with data, in the chosen marketplace. For each week with sales:
  units and the average price as a share of the list price.
- **Shown only if** the product sold in at least 26 of those weeks and in at least 80% of the weeks since its
  first sale there, at three or more price levels (5% of the list price wide) seen in at least 3 weeks each.
- **Model:** Poisson regression of weekly units on log(price share), with log(1 + the rest of the category's
  weekly units) as a control for sale events and seasons. The price coefficient is the elasticity: −2 means a
  10% lower price goes with about 20% more units. A 90% range is given; if it includes 0, the page says there is
  no clear link.
- **Limit:** most price changes come from sale events, when demand also rises for other reasons. The category
  control removes part of that, not all, so treat the number as a rough guide, not a promise.

## Recommendations

Worked out on each request from numbers that are already tested: the stock plan (lead time 14 ± 4 days),
the product and category forecasts, the pricing report for the last 90 days and the churn report. Each has
a title, reason, supporting numbers, expected impact, confidence and suggested action. Nothing is carried out
automatically; accepting only records the decision.

| Kind | When | Impact shown | Confidence |
|---|---|---|---|
| Restock | Stock is out, or at or below the reorder point | Units (and ₹ at the average price) that may be missed before new stock arrives: d × lead time − on hand | From the product forecast's backtest miss on the 4-week total: under 30% High, under 60% Medium, else Low; slow sellers Low |
| Loses money on each unit | Average price below break-even, or no price can cover costs | Profit lost in the last 90 days (before advertising) | By units sold (below) |
| Make more | Units in the last 8 in-stock weeks at least 25% above the 8 before, and at least 16 units | Extra units if the higher rate holds × profit a unit | As restock |
| Make less | Overstocked, and either stock lasts over 2 × the overstock limit or units fell at least 25% | Stock value at cost beyond the overstock limit | High if even the top of the forecast range would leave over the overstock limit of stock; else Medium |
| Review the price | Profitable, but the price is less than 10% above break-even | 1% more on the average price × the share of each rupee left after returns, RTO, GST and commission × units, "if sales held" | By units in 90 days |
| Category demand rising | Last 30 days' units at least 20% above the 30 before, and at least 30 units | The category forecast for the next 30 days, with its range | From the category forecast's backtest miss: under 30% High, else Medium; untested Low |
| Win back customers | High churn risk and spend in the top quarter of customers active in the last year | Their yearly spend, and the part at risk (spend × churn probability) | Model shown: High if its PR-AUC is at least 0.8, else Medium; simple rule Low |

Confidence by units sold (loses money, price review): 50 or more High, 20 or more Medium, fewer Low.

- **Conflicts:** "make more" is held back, with the reason, if the product loses money on each unit or its stock
  already counts as overstock. A restock of a product that loses money keeps a warning and drops one confidence
  level. "Make more" of a product with a thin margin carries a note pointing to its price review.
- **Order:** by kind (restock, loses money, make more, make less, price review, category, customers), then by
  impact in rupees. At most 10 of each kind are listed; the page says how many more there are.
- **Decisions:** owners, admins and analysts can accept, dismiss or reopen; viewers can only read. Each decision
  is a new row in `recommendation_decisions` (never changed or deleted), with who and when. An accepted or
  dismissed recommendation leaves the open list for 30 days; if the rule still finds it after that, it comes back
  showing the earlier decision. Reopening brings it back at once.

## Exports

- **What:** Products, Pricing, Stock and reorder, Customers and Advice, as CSV, Excel (.xlsx) or PDF, from the
  Export button on each page. Owners, admins and analysts can export; viewers cannot.
- **Same as the screen:** the export calls the same report code with the page's own filters (period,
  marketplace, score weights, stock settings), so the numbers match the page. Checked row by row for pricing,
  products and stock.
- **Formula injection:** any text cell that starts with =, +, -, @, a tab or a carriage return is written with a
  leading apostrophe, so a spreadsheet shows it as text and never runs it. Numbers are written as numbers. In
  Excel every text cell is stored as text, never as a formula.
- **Demo data:** files from synthetic data say "SYNTHETIC DEMO DATA" at the top and in the file name.
- **PDF:** landscape A4 with the main columns only; amounts say "Rs" because the built-in PDF fonts have no
  rupee sign. CSV files start with a byte-order mark so Excel reads ₹ correctly.

## Periods

- Both the start and the end date are included.
- The quick periods (30 days, 90 days, 12 months, all data) count back from the last day that has data,
  not from today, so demo data that ends in the past still shows a full period. The default is 90 days.
  "All data" covers at most 3 years.
- Changes compare with the period of the same length just before.
- **Provisional:** customers can return orders for 30 days, so a period or month that ends within
  30 days of the last day of data is marked provisional. Its net sales and profit can still go down.
- When a period starts or ends in the middle of a month, the chart says that month is only partly counted.

## Not checked yet

GST on marketplace fees is treated as recoverable and left out of profit. TCS and TDS appear only in
settlements. Have an accountant confirm this before real use.
