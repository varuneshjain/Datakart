# How MarketMind AI calculates its numbers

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
