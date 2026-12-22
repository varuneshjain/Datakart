# How MarketMind AI calculates sales numbers

Every sales number on the dashboard comes from `backend/app/analytics/sales.py`.
`backend/scripts/cross_check_sales.py` recalculates the same numbers with Pandas
from the demo CSV files and fails if any of them differ.

## Rules used everywhere

- **Dates are Indian Standard Time.** An order belongs to the day it was placed in India.
- **Cancelled and RTO items are not sales.** RTO means the parcel came back before it was delivered.
- **A return counts against the period of its order.** If a September order is returned in October,
  the refund lowers September's net sales. A month's numbers then always describe the same orders.
- **Selling prices include GST,** as they do on Indian marketplaces.
- **Blinkit and Zepto purchase orders** are counted like any other order. Their "customer" is the platform.

## The numbers

| Number | How it is calculated |
|---|---|
| Gross sales | Quantity × selling price, for every item that is not cancelled or RTO |
| Refunds | Money paid back for returned items |
| Net sales | Gross sales − refunds |
| GST | For each item: (its net sales) × rate ÷ (100 + rate), added up. The rate is the one stored on the item |
| Net sales excluding GST | Net sales − GST |
| Orders | Number of different orders with at least one counted item |
| Units sold | Quantity of all counted items |
| Average order value | Gross sales ÷ orders. Empty when there are no orders |
| Return rate | Units returned ÷ units delivered (delivered or later returned) × 100. Empty when nothing was delivered |
| Cancelled units, RTO units | Quantity of items with that status |

## Periods

- Both the start and the end date are included.
- The quick periods (30 days, 90 days, 12 months, all data) count back from the last day that has data,
  not from today, so demo data that ends in the past still shows a full period. The default is 90 days.
- "All data" covers at most 3 years.
- When a period starts or ends in the middle of a month, that month on the chart is only partly counted.
- The change shown next to each number compares with the period of the same length just before it.

## Not included yet

Marketplace fees, shipping, advertising and product cost are not subtracted here.
Profit comes in a later phase.
