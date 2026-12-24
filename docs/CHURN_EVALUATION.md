# Churn model evaluation

Made on 24/12/2026 by `scripts/churn_report.py`. **SYNTHETIC DEMO DATA**: these results describe made-up customers, not a real business.

**Churn:** a customer with at least one earlier order who places no order in the next 90 days.

## Data

- Customer orders from 01/06/2025 to 30/11/2026.
- Training: 7 monthly snapshots, 30/11/2025 to 31/05/2026 (3,670 customer rows).
- Test: the snapshot of 31/08/2026: 600 churned and 279 stayed. No training outcome reaches the test day.
- Leakage test passed: every snapshot is the same when all later data is deleted.
- Model features: recency_days, tenure_days, orders_90, orders_365, average_order_value_365, return_rate_365, and the marketplace.

## Results on the test snapshot

| Model | PR-AUC | ROC-AUC | Brier score | Top-decile lift |
|---|---|---|---|---|
| Simple rule (days since last order) | 0.907 | 0.858 | 0.139 | 1.38 |
| Logistic regression | 0.949 | 0.902 | 0.122 | 1.45 |
| Random forest | 0.962 | 0.932 | 0.101 | 1.43 |

Higher is better for PR-AUC, ROC-AUC and lift; lower is better for the Brier score. With 68% of test customers churning, the highest possible top-decile lift is 1.46.

## Decision

- **Kept: logistic regression.** Random forest replaces logistic regression only if its PR-AUC is at least 0.02 higher and its Brier score is not worse.
- **Display gate: open.** The model beats the simple rule on the test snapshot. The model must beat the simple rule's PR-AUC by 0.01 and its ROC-AUC, with at least 100 customers in each class of the test snapshot.
- Risk levels on the page: high from 70%, medium from 40%.

## Calibration of the kept model

Test customers in ten equal groups by predicted risk.

| Group | Customers | Average predicted risk | Actual churn rate |
|---|---|---|---|
| 1 | 88 | 16% | 19% |
| 2 | 88 | 36% | 14% |
| 3 | 88 | 54% | 36% |
| 4 | 88 | 69% | 60% |
| 5 | 88 | 82% | 82% |
| 6 | 88 | 88% | 82% |
| 7 | 88 | 90% | 94% |
| 8 | 88 | 92% | 98% |
| 9 | 88 | 93% | 99% |
| 10 | 87 | 96% | 99% |
