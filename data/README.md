# Data

## Synthetic demo data

`generator/generate.py` creates a demo dataset for an Indian clothing business: 100 products, 300 variants, 1,000 customers and 5,000 orders over 01/06/2025 to 30/11/2026, with returns, stock, expenses and payouts.

- Every row is labelled `SYNTHETIC DEMO DATA`. None of it is real.
- Fees, commissions and discounts in `generator/config.py` are assumptions for the demo, not real marketplace rates.
- The same command always creates the same files.
- `generator/validate.py` checks the data before any file is written.

The CSV files go to `data/synthetic/`. Git ignores them because they can be made again at any time.

## Real data

Put real marketplace exports only in `data/private/`. Git ignores that folder.
