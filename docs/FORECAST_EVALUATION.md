# Demand forecast evaluation

Made on 24/12/2026 by `scripts/forecast_report.py`. **SYNTHETIC DEMO DATA**: these results describe made-up sales, not a real business.

## Method

- Demand per day from customer orders, 01/06/2025 to 30/11/2026. Cancelled items and platform purchase orders are left out. Order value includes GST and is before returns.
- Rolling backtests: from up to 12 start days, 14 days apart, each model forecasts the next 30 days using only earlier days (at least 180 days of history).
- Baselines: 28-day average and same day last week. Candidates: exponential smoothing with a damped trend (weekly pattern only when the data shows one) and TSB.
- A candidate is used only if its WAPE is at least 1% lower than the best baseline's and its MASE is lower too. Otherwise the best baseline is used.
- **WAPE:** total absolute daily error ÷ total actual demand. **MASE:** average daily error ÷ the average change from a day to the same day a week earlier in the history. Lower is better; for forecasts up to 30 days ahead, values above 1 are normal. **30-day total off by:** how far the forecast 30-day total was from the actual total, averaged over backtests.
- 80% ranges come from the used model's own backtest errors, scaled by the demand level before each start. "Held the actual" checks each backtest against a range built only from earlier backtests (from the 5th on), so it is an honest test. Close to 80% is right.
- 18 months is less than two yearly cycles, so the models do not know the yearly season (for example a festive peak followed by a quieter month).

## Units

### Whole business: every model, 12 backtests from 31/05/2026

| Model | Kind | WAPE (daily) | MASE | 30-day total off by | 80% range held the actual |
|---|---|---|---|---|---|
| 28-day average | baseline | 37.3% | 1.53 | 22.4% | 70.8% |
| Same day last week | baseline | 43.8% | 1.80 | 21.3% | 75.8% |
| Exponential smoothing | candidate | 36.1% | 1.49 | 20.1% | 72.5% |
| TSB (days with no sales) **(used)** | candidate | 35.7% | 1.47 | 20.6% | 73.3% |

### Each series: model used and the next 30 days

| Series | Model used | WAPE (daily) | 30-day total off by | 80% range held | Next 30 days | 80% range |
|---|---|---|---|---|---|---|
| Total | TSB (days with no sales) | 35.7% | 20.6% | 73.3% | 673 | 530 – 1,093 |
| Dresses | Exponential smoothing | 70.0% | 25.0% | 74.2% | 40 | 28 – 52 |
| Ethnic Sets | TSB (days with no sales) | 65.1% | 36.7% | 88.7% | 85 | 67 – 167 |
| Hoodies | 28-day average | 80.5% | 59.9% | 87.9% | 93 | 71 – 245 |
| Jackets | Exponential smoothing | 67.9% | 49.6% | 80.8% | 83 | 69 – 244 |
| Jeans | 28-day average | 67.9% | 28.8% | 90.4% | 49 | 35 – 71 |
| Kids Sets | TSB (days with no sales) | 61.9% | 31.0% | 85.8% | 70 | 50 – 123 |
| Kurtas | TSB (days with no sales) | 66.8% | 29.7% | 81.7% | 94 | 72 – 173 |
| Shirts | 28-day average | 65.7% | 19.5% | 89.2% | 64 | 51 – 95 |
| T-Shirts | 28-day average | 70.7% | 28.9% | 90.4% | 41 | 24 – 52 |
| Track Pants | 28-day average | 76.3% | 35.0% | 85.8% | 50 | 33 – 82 |

## Order value (₹)

### Whole business: every model, 12 backtests from 31/05/2026

| Model | Kind | WAPE (daily) | MASE | 30-day total off by | 80% range held the actual |
|---|---|---|---|---|---|
| 28-day average | baseline | 35.2% | 1.29 | 19.9% | 77.5% |
| Same day last week | baseline | 42.4% | 1.55 | 17.6% | 77.9% |
| Exponential smoothing | candidate | 34.8% | 1.28 | 17.8% | 77.5% |
| TSB (days with no sales) **(used)** | candidate | 33.8% | 1.24 | 16.8% | 78.3% |

### Each series: model used and the next 30 days

| Series | Model used | WAPE (daily) | 30-day total off by | 80% range held | Next 30 days | 80% range |
|---|---|---|---|---|---|---|
| Total | TSB (days with no sales) | 33.8% | 16.8% | 78.3% | ₹984,340 | ₹865,443 – ₹1,541,284 |
| Dresses | 28-day average | 71.0% | 23.8% | 87.1% | ₹57,706 | ₹42,967 – ₹71,416 |
| Ethnic Sets | 28-day average | 64.2% | 33.9% | 93.3% | ₹176,562 | ₹132,086 – ₹336,351 |
| Hoodies | TSB (days with no sales) | 79.7% | 59.0% | 75.0% | ₹122,413 | ₹110,270 – ₹321,698 |
| Jackets | Exponential smoothing | 68.2% | 45.1% | 83.8% | ₹273,110 | ₹250,315 – ₹704,815 |
| Jeans | 28-day average | 67.9% | 25.5% | 90.0% | ₹74,346 | ₹54,336 – ₹106,061 |
| Kids Sets | 28-day average | 62.0% | 31.1% | 89.2% | ₹54,792 | ₹42,769 – ₹88,711 |
| Kurtas | TSB (days with no sales) | 65.8% | 27.1% | 81.2% | ₹101,990 | ₹75,943 – ₹182,263 |
| Shirts | 28-day average | 65.7% | 15.0% | 88.3% | ₹72,625 | ₹63,898 – ₹96,827 |
| T-Shirts | 28-day average | 69.7% | 21.9% | 90.4% | ₹22,676 | ₹15,198 – ₹28,032 |
| Track Pants | Exponential smoothing | 72.4% | 24.3% | 84.2% | ₹41,497 | ₹30,389 – ₹60,938 |

## Products (weekly units)

- Weeks are 7-day blocks ending 30/11/2026. Forecast: the next 4 weeks.
- A product is forecast if it sold at least 1 unit a week on average over the last 26 weeks (stockout weeks not counted) and has 26 weeks of history: **50 products**. **50 products** are labelled "insufficient data" and show their average rate only.
- Stockout week: the product's sizes and colours were in stock on fewer than 50% of the days. Not scored; in a model's history it is replaced by the average of the 8 weeks before it.
- Baselines: 8-week average and last week. Candidates: exponential smoothing with a damped trend, TSB, and one gradient-boosting model trained across all products. One model is chosen for all products, by errors pooled across products.

### Every model, 12 backtests (4 weeks each), pooled across products

| Model | Kind | WAPE (weekly) | MASE | 4-week total off by | 80% range held the actual |
|---|---|---|---|---|---|
| 8-week average | baseline | 60.1% | 1.34 | 59.3% | 89.2% |
| Last week | baseline | 75.1% | 1.70 | 96.0% | 81.8% |
| Exponential smoothing | candidate | 60.4% | 1.35 | 58.1% | 81.1% |
| TSB (weeks with no sales) **(used)** | candidate | 58.7% | 1.31 | 51.8% | 83.4% |
| Gradient boosting across products | candidate | 66.6% | 1.49 | 78.6% | 76.3% |

TSB (weeks with no sales) beat the best simple method (8-week average) in the backtests, pooled across products. MASE here compares with the average change from one week to the next.

### Top 10 products by forecast (TSB (weeks with no sales))

| Product | Category | Average a week (last 26) | Next 4 weeks | 80% range |
|---|---|---|---|---|
| MM-SHT-005 Heritage Khadi Shirt | Shirts | 9.5 | 40 | 22 – 88 |
| MM-KRT-004 Urban Khadi Kurta | Kurtas | 6.4 | 27 | 13 – 68 |
| MM-HOD-004 Slim Fit Modal Hoodie | Hoodies | 4.7 | 27 | 10 – 73 |
| MM-ETH-003 Slim Fit Rayon Ethnic Sets | Ethnic Sets | 4.3 | 20 | 11 – 45 |
| MM-JNS-002 Classic Denim Jeans | Jeans | 4.6 | 18 | 10 – 41 |
| MM-KRT-006 Premium Modal Kurta | Kurtas | 4.2 | 18 | 9 – 43 |
| MM-KID-002 Everyday Rayon Kids Sets | Kids Sets | 3.5 | 17 | 6 – 46 |
| MM-JNS-010 Urban Khadi Jeans | Jeans | 3.7 | 15 | 9 – 34 |
| MM-JKT-004 Everyday Rayon Jacket | Jackets | 2.6 | 14 | 4 – 42 |
| MM-KID-005 Classic Cotton Kids Sets | Kids Sets | 3.0 | 13 | 6 – 33 |

## Reading these numbers

- One category sells only a few units a day, so daily errors are large even for a good model. The 30-day total is the more useful number for planning stock.
- Results on synthetic data show that the method works end to end, not how accurate it will be on real sales.
