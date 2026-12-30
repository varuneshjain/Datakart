# DataKart: Implementation Plan

Status: **Phases 1 to 9 are complete. Phase 10 is next.**
Written: 16/12/2026. Last updated: 26/12/2026.
Scope: architecture, folder structure, roadmap, dependencies and acceptance criteria.

Changes on 17/12/2026: development uses hosted Supabase instead of Docker (D4), migrations use a small Python script instead of the Supabase CLI, and sign-in, organizations and the app shell moved from Phase 1 to Phase 2.

---

## 1. Main decisions

The plan follows these defaults unless one is changed here.

| # | Question | Default | Why it matters |
|---|---|---|---|
| D1 | Blinkit and Zepto do not fit a "customer places an order with the seller" model. How are they stored? | Orders get an `order_type`: `consumer` or `platform_po`. Platform purchase orders have no customer. | Otherwise order value, churn and cancellation figures mix retail orders with bulk supply. See 2.1. |
| D2 | Customer segmentation and churn need a stable customer ID. Real marketplaces may not supply one. | Build both modules on demo data. Show "not available for this source" when a connected source has no customer ID. | Two of the 13 modules may not work on real marketplace data. See 2.2. |
| D3 | 5,000 orders is too few for daily forecasts per product. | Daily forecasts by category, weekly and monthly by product, and only where there is enough history. | See 2.3. |
| D4 | Which database is used for development? | One hosted Supabase project in Mumbai (`ap-south-1`). No Docker. | The development laptop has 8 GB of RAM, which is tight for Docker. A separate project is needed before real customers use the app. |
| D5 | Is the "AI" recommendation engine a language model? | No. It uses rules over calculated metrics and model outputs. A language model could later reword the text, never produce the numbers. | Every recommendation stays traceable, as section 9 of the brief requires. |
| D6 | What is the minimum version you could demonstrate? | End of Phase 5: login, import, KPIs, sales, products and categories. | Gives you a working product if time runs short. |

---

## 2. Findings that change the design

### 2.1 Quick commerce is a different business model

Blinkit moved to an inventory-led model on 1 September 2025: it sends brands purchase orders, buys the stock and resells it [1]. A self-serve Seller Hub route also exists, and the model depends on the account [2]. Sources disagree about Zepto: one describes an inventory-led model [3], another a move to a marketplace in January 2025 [4].

**Design response:** the model is a property of each marketplace connection (`marketplace` or `purchase_order`), not hardcoded per brand. Platform purchase orders count towards net sales, units and profit. They are excluded from average order value, cancellation rate, RFM and churn.

### 2.2 Customer identity is restricted

Amazon gives buyer names and emails only to apps approved for restricted roles, such as tax invoicing or direct-to-consumer shipping [5]. Analytics is not among the roles listed there. Flipkart, Meesho and Myntra have not been checked; do that before Phase 9.

**Design response:**
- Customers are identified by `(marketplace, external_customer_ref)`. The same person on two marketplaces is two customers. No cross-marketplace matching is attempted.
- Email, phone and street-address columns are dropped on import. City, state and PIN code are kept.

### 2.3 The demo dataset is sparse

Assuming about 1.4 items per order and 1.1 units per item, 5,000 orders is about 7,700 units over 18 months.

| Level | Average units per day |
|---|---|
| Per product (100) | 0.14 |
| Per variant (300) | 0.05 |
| Best-selling product (estimate) | 1.7 |
| 50th-ranked product (estimate) | 0.08 |

The ranked rows assume a typical skew, with sales falling as rank^-0.8. On that assumption only about the top 20 products sell one unit a week or more.

**Design response:** forecast at the level the data supports (section 9.3). The generator also accepts `--scale`, so a 50,000-order dataset can be made for forecasting work without changing the 5,000-order default.

### 2.4 Results on synthetic data prove nothing about accuracy

A model trained on generated data learns the generator's own rules. Good scores show that the pipeline works, not that predictions are accurate.

**Design response:** every evaluation screen for demo data says so. The generator's hidden settings (for example, a customer's true churn tendency) are never written to the dataset.

### 2.5 GST changed inside the demo period

From 22 September 2025, garments up to ₹2,500 per piece are taxed at 5% and those above at 18%. Previously the limit was ₹1,000 and the higher rate 12% [6][7].

**Design response:** a `tax_rates` table with effective dates, and the applied rate stored on each order item. Demo data covers 01/06/2025 to 30/11/2026, so it exercises both rules.

### 2.6 The newest TypeScript does not work with this stack

npm's latest TypeScript is 7.0.2, but the current `openapi-typescript` requires 5.x and `typescript-eslint` requires below 6.1. **Pin TypeScript to 5.9.** With that pin, the full frontend package set resolved without conflicts on 16/12/2026.

---

## 3. Architecture

```
Browser
  |  signs in with Supabase Auth, receives a JWT
  v
Next.js frontend  --- REST + JWT --->  FastAPI backend
  (no business calculations)             |- api/        routes, validation
                                         |- services/   use cases
                                         |- analytics/  KPI definitions
                                         |- importers/  CSV/Excel adapters
                                         |- repositories/  SQL
                                         v
                                   PostgreSQL (Supabase), row-level security
                                         ^
                                         |  writes predictions + evaluation
                                   ml-engine (scheduled or manual jobs)
```

| Area | Decision | Reason |
|---|---|---|
| Data access | The browser uses Supabase only for sign-in. All business data goes through FastAPI. | One place for validation and metric definitions. |
| KPI calculation | SQL in `backend/app/analytics`, cross-checked in tests by an independent Pandas calculation. | One definition per metric, with a real check. |
| Machine learning | Jobs write to `model_runs`, `predictions` and `recommendations`. The API only reads them. | No training inside a web request. |
| Migrations | Plain SQL applied by `backend/scripts/migrate.py`. No Alembic. | Access policies are SQL anyway, and the script needs no extra tools. |
| API types | Frontend types generated from FastAPI's OpenAPI schema. | A contract change breaks the build, not the user. |
| Background work | FastAPI background tasks with a status row in the database. | Enough for a prototype. Add a queue when imports outgrow it. |
| Dates | Stored in UTC, grouped by day in Asia/Kolkata, shown as DD/MM/YYYY. | Otherwise late-evening orders land on the wrong day. |
| Money | `numeric(14,2)`, INR. Never floating point. | Prevents rounding drift. |

### 3.1 Security and tenant isolation

1. FastAPI verifies the Supabase JWT against the project's public keys (JWKS), checking issuer, audience and expiry.
2. FastAPI connects as a dedicated database role that **does not own the tables and cannot bypass row-level security**. Connecting as `postgres` or with the secret key would silently disable every policy.
3. Each request runs in one transaction that sets the user's claims with transaction-local settings, so a pooled connection cannot leak identity to the next request.
4. Policies allow only rows whose `organization_id` belongs to one of the user's organizations.
5. The frontend sends the active organization in a header. The backend checks membership and also filters every query by it.
6. Child tables use composite foreign keys `(organization_id, parent_id)`, so a row cannot point to another tenant's record.
7. Business tables live in an `app` schema that is not exposed through Supabase's public data API.
8. Use Supabase's newer publishable and secret keys. The older `anon` and `service_role` keys are being retired, with late 2026 given as a provisional date [8]. The secret key exists only in the backend environment.

Roles: `owner`, `admin`, `analyst` (read and export), `viewer` (read only). Members are added by the email of an existing account; only owners give or change the owner and admin roles, and a business always keeps one owner (migration 0006).

---

## 4. Folder structure

```
marketmind-ai/
├── frontend/
│   ├── src/app/            # routes: (auth)/ and (dashboard)/
│   ├── src/components/     # ui/, charts/, tables/, layout/
│   ├── src/features/       # one folder per module
│   ├── src/lib/            # API client, Supabase client, formatters
│   └── tests/
├── backend/
│   ├── app/
│   │   ├── api/v1/
│   │   ├── core/           # config, auth, errors, logging
│   │   ├── schemas/        # Pydantic models
│   │   ├── services/
│   │   ├── repositories/
│   │   ├── analytics/      # KPI SQL and definitions; no FastAPI imports
│   │   └── importers/      # base interface, CSV, Excel
│   └── tests/
├── ml-engine/
│   ├── marketmind_ml/      # features/, segmentation/, churn/, forecasting/,
│   │                       # inventory/, recommendations/, evaluation/
│   └── tests/
├── database/
│   ├── migrations/
│   └── seeds/              # marketplaces, tax rates
├── data/
│   ├── generator/          # synthetic data scripts
│   ├── synthetic/          # generated CSVs
│   └── templates/          # import templates
├── docs/
└── tests/                  # end-to-end and tenant-isolation tests
```

Import direction is one way: `api → services → repositories/analytics`. `ml-engine` never imports from `backend/app/api`.

---

## 5. Data model

Every business table has `id`, `organization_id`, `created_at` and `updated_at`. Transaction tables also have `data_source` (`synthetic`, `csv_import` or `api`) and `import_batch_id`.

| Group | Tables | Key points |
|---|---|---|
| Tenancy | `organizations`, `profiles` (users), `organization_members` | `profiles.id` matches the Supabase user ID |
| Marketplaces | `marketplaces`, `marketplace_connections` | Connection holds status and business model |
| Catalogue | `categories`, `products`, `product_variants`, `variant_costs`, `marketplace_sku_mappings` | Costs have effective dates, so past profit does not change when a cost does |
| Customers | `customers` | Unique on organization, marketplace and external reference |
| Sales | `orders`, `order_items`, `returns` | Unique on organization, marketplace and external order ID |
| Stock | `inventory`, `inventory_snapshots` | Daily snapshots are required for turnover |
| Finance | `settlements`, `expenses`, `tax_rates` | Expenses can attach to an item, an order or the organization |
| Intelligence | `model_runs`, `predictions`, `recommendations` | Each prediction links to the run and its evaluation |
| Operations | `import_batches`, `import_errors` | Row-level error reporting |

Added beyond your section 10: `organization_members`, `categories`, `variant_costs`, `inventory_snapshots`, `tax_rates`, `model_runs`, `import_batches` and `import_errors`. Without these, the required metrics cannot be calculated or traced correctly.

Order item status: `placed → shipped → delivered → returned`, or `cancelled`, or `rto` (returned to origin undelivered). Return-to-origin is kept separate from customer returns because the causes and fixes differ.

Main indexes: `(organization_id, ordered_at)`, `(organization_id, marketplace_id, ordered_at)`, `(organization_id, variant_id)` on items, and `(organization_id, variant_id, snapshot_date)` on snapshots.

### Synthetic dataset

100 products, 300 variants, 1,000 customers and 5,000 orders, plus items, returns, inventory, costs and expenses.

- Fixed random seed: the same command always gives identical files.
- Realistic behaviour: festive demand, size curves, different return rates by category and marketplace, stockouts.
- Commission and shipping rates are **illustrative assumptions** in one config file, not actual marketplace rates.
- Every CSV has a `data_label` column containing `SYNTHETIC DEMO DATA`, and the app shows a permanent banner while demo data is in view.
- A validator checks IDs, relationships, date order, stock balance and order totals.

---

## 6. KPI definitions

These are the single source of truth. All figures respect the date, marketplace and category filters, and are grouped by order date.

| Metric | Definition |
|---|---|
| Total revenue | Selling price after seller discount × quantity, GST included, excluding cancelled items |
| Net sales | Total revenue − value of customer returns and RTO − GST on the remainder |
| Total orders | Distinct orders placed, including cancelled |
| Units sold | Units not cancelled, returned or RTO |
| Average order value | Total revenue ÷ orders not fully cancelled (consumer orders only) |
| Gross profit | Net sales − product cost of units sold |
| Net profit | Gross profit − commission, shipping (both ways), platform fees, advertising, unsellable-return write-offs and other recorded expenses |
| Profit margin | Net profit ÷ net sales |
| Return rate | Customer-returned units ÷ delivered units (delivered includes those later returned) |
| RTO rate | RTO units ÷ shipped units |
| Cancellation rate | Fully cancelled orders ÷ orders placed (consumer orders only) |
| Sales growth | Net sales ÷ net sales of the previous period of equal length − 1 |
| Inventory turnover | Cost of units sold ÷ average daily inventory at cost, annualised |

Rules:
- A zero denominator returns "not available", never 0% or infinity.
- Periods whose return window is still open are marked **provisional**, because returns will still arrive.
- If any product cost is missing, profit shows the share of sales covered by known costs.
- GST on marketplace fees is treated as recoverable and left out of profit. TCS and TDS appear only in settlements. **Have an accountant confirm this before real use.**

Worked example, used as a unit test (fee values are illustrative):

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

---

## 7. API outline

All routes are under `/api/v1`, need a valid token (except health), and use one error format: `{code, message, details, request_id}`.

| Area | Routes |
|---|---|
| System | `GET /health`, `GET /me` |
| Organizations | `POST /organizations`, `GET/PATCH /organizations/{id}`, members |
| Imports | `POST /imports`, `GET /imports/{id}`, `GET /imports/{id}/errors`, `GET /import-templates/{type}` |
| Analytics | `GET /analytics/overview`, `/sales`, `/products`, `/categories` |
| Customers | `GET /customers`, `/customers/segments`, `/customers/churn` |
| Planning | `GET /inventory`, `/inventory/alerts`, `/pricing`, `/forecasts` |
| Recommendations | `GET /recommendations`, `PATCH /recommendations/{id}` (accept or dismiss) |
| Other | `/marketplace-connections`, `/reports`, `/settings` |

---

## 8. Frontend

- Navy `#12284C` for navigation and headings, white surfaces, light blue `#5BA4E6` accents. Positive and negative values always carry a sign or icon, not colour alone.
- Filters live in the URL, so a view can be bookmarked and shared.
- Every data view has four states: loading, empty, error with retry, and populated.
- Amounts use Indian grouping (₹12,34,567).
- **The sidebar lists only modules that work.** Modules appear as their phase ships, which keeps the "no non-functional buttons" rule.

| Module | Phase |
|---|---|
| Overview, Sales Analytics | 4 |
| Product Intelligence, Category Analytics | 5 |
| Customer Intelligence, Customer Churn | 6 |
| Demand Forecasting, Inventory Management | 7 |
| Pricing Intelligence, AI Recommendations | 8 |
| Marketplace Integrations, Reports and Exports | 9 |
| User Settings | Basic in 2, complete in 9 |

---

## 9. Machine learning

### 9.1 Segmentation
RFM scores assign the five named segments by explicit, documented rules. K-Means runs alongside as a comparison; its cluster count is chosen by silhouette score and stability. K-Means does not name the segments, because its clusters have no guaranteed meaning.

### 9.2 Churn
- **Definition:** a customer with at least one earlier order who places none in the next 90 days.
- **Data:** monthly snapshots from 30/11/2025 to 31/08/2026. Features use only information available on the snapshot date.
- **Validation:** train on snapshots up to 31/05/2026 and test on 31/08/2026, so no training outcome overlaps the test period.
- **Models:** logistic regression baseline against random forest, both compared with a simple "days since last order" rule.
- **Metrics:** PR-AUC, ROC-AUC, Brier score and top-decile lift.
- **Reasons:** each customer's largest feature contributions, in plain words. Logistic regression is kept unless random forest is clearly better.
- **Display gate:** if the model does not beat the simple rule, or the test set has fewer than 100 customers in either class, show a rule-based risk level labelled as such.

### 9.3 Forecasting

| Level | Granularity | Condition |
|---|---|---|
| Category and total | Daily, monthly | Always |
| Product | Weekly, monthly | Averages at least 1 unit a week over 26+ weeks |
| Product below that | Average rate only | Labelled "insufficient data" |

- Baselines: moving average and seasonal naive. Candidates: exponential smoothing, Croston/TSB for intermittent demand, and one XGBoost model across products.
- Rolling backtests report WAPE, MASE and how often the 80% interval contained the actual value. A candidate is used only if it beats the baseline.
- Days out of stock are excluded, since zero sales then does not mean zero demand.
- 18 months is less than two yearly cycles, so yearly seasonality is not claimed as learned.

### 9.4 Inventory
- Safety stock = z × √(L × σd² + d² × σL²)
- Reorder point = d × L + safety stock

Here d is average daily demand, σd its standard deviation, L lead time in days, σL its standard deviation, and z the service-level factor (1.65 for 95%). The formula is unreliable for very slow sellers, so those get a simple minimum stock level instead. Overstock means more than 90 days of cover by default. Each business can save its own lead time, service level and overstock limit in Settings (owners and admins); the Stock page can also try other values without saving them.

### 9.5 Product score and pricing
- Product score: weighted percentiles of net sales, margin, growth and return rate. The weights are shown and editable.
- Pricing: break-even price, margin at current price and discount depth. Price sensitivity is estimated only with at least three price points and adequate sales. There is no competitor pricing, because there is no source for it.

### 9.6 Recommendations
Each rule produces a title, reason, supporting metrics, expected impact, confidence and suggested action.

- **Expected impact** is a range with its formula shown.
- **Confidence** (high, medium or low) comes from data volume and backtest results, not a made-up percentage.
- Conflicting suggestions for one product are resolved before display.
- Accepting a recommendation records the decision. It changes nothing else.

---

## 10. Dependencies

These are the planned versions, checked on 16/12/2026. Packages are added only in the phase that needs them. What is installed today is listed in [TECH_STACK.md](TECH_STACK.md).

| Frontend | Version | | Backend and ML | Version |
|---|---|---|---|---|
| Node.js | 22 | | Python | 3.13 (3.12 minimum) |
| Next.js | 16.5 | | FastAPI | 0.168 |
| React | 19.3 | | Pydantic | 2.14 |
| **TypeScript** | **5.9 (not 7)** | | SQLAlchemy (Core) | 2.1 |
| Tailwind CSS | 4.3 | | psycopg | 3.3 |
| Recharts (+ react-is) | 3.11 | | PyJWT | 2.15 |
| Lucide React | 1.93 | | Pandas / NumPy | 3.1 / 2.5 |
| supabase-js / ssr | 2.120 / 0.12 | | scikit-learn | 1.10 |
| TanStack Query / Table | 5.108 / 9.3 | | XGBoost | 3.4 |
| Zod | 4.6 | | statsmodels | 0.15 |
| ESLint | 10 | | Pandera / openpyxl | 0.36 / 3.1 |
| Vitest / Playwright | 5.1 / 1.66 | | pytest / Ruff / mypy | 9.2 / 0.17 / 2.4 |

Tools and accounts: Git, GitHub, pip (Python packages) and a Supabase account. XGBoost, statsmodels and scikit-learn are installed only from Phase 6 onwards.

---

## 11. Roadmap

Effort is a rough estimate in working days for one developer using Cursor. It is not a commitment; revise it after Phase 2.

| Phase | Deliverable | Done when | Days |
|---|---|---|---|
| **1. Foundation** | Repository, backend, frontend, database connection, tests, documentation | Section 12.1 passes | 2 |
| **2. Accounts and data** | Sign-in, organizations, app shell, full schema, policies, generator, validator | Section 12.2 passes; data loads with zero validation errors | 7 |
| **3. Imports** | CSV/Excel upload, mapping, error report | Re-importing a file creates no duplicates; bad rows are listed with reasons | 4 |
| **4. KPIs** | Overview and Sales Analytics | SQL and Pandas agree to ₹0.01 on every KPI | 6 |
| **5. Products** | Product Intelligence and Category Analytics | Product and category totals equal the overview total | 4 |
| *Minimum demonstrable version* | | | *23* |
| **6. Customers** | Segments and churn | Evaluation report exists; leakage tests pass; display gate works | 6 |
| **7. Demand** | Forecasts and inventory | Backtest report exists; insufficient-data products are labelled | 6 |
| **8. Decisions** | Pricing and recommendations | Every recommendation has all six fields and traceable metrics | 5 |
| **9. Operations** | Integrations, reports, settings | Exports match the screen; integrations show true status only | 4 |
| **10. Release** | Security review, performance, deployment, guide | End-to-end tests pass on the hosted version | 4 |
| **Total** | | | **48** |

### Checklist

**Phase 2**
- [x] Tables for organizations and users
- [x] Restricted database role, replacing the `postgres` login
- [x] Sign up, sign in, sign out and organization creation (password reset still to do)
- [x] App shell (header navigation)
- [ ] GitHub Actions workflow
- [x] Migrations for all tables in section 5, with constraints and indexes
- [x] Row-level security policy for every table, with checks in `check_security.py`
- [x] Seeds for marketplaces and dated tax rates
- [x] Generator, validator and loader

**Phase 3**
- [ ] Adapter interface that future API integrations will also use
- [x] Templates, column name matching and preview
- [x] Validation, duplicate protection, size limits, personal-data column removal
- [x] Import history with downloadable error report

**Phase 4**
- [x] KPI module matching section 6, including the worked example as a test (definitions in [METRICS.md](METRICS.md); every number cross-checked with Pandas by `scripts/cross_check_sales.py`)
- [x] Global date and marketplace filters, kept in the page address (quick periods on screen; any start and end date through the API)
- [x] Overview and Sales pages with all four view states
- [x] Faster read rules (migration 0004): the dashboard went from about 6.5 seconds to 0.3 seconds

**Phase 5**
- [x] Best sellers, slow movers, high-margin and high-return lists
- [x] Product score with visible weights (weights change on the Products page)
- [x] Category comparison and trend; product detail page with sizes, colours and stock (all cross-checked with Pandas)

**Phase 6**
- [x] RFM rules and K-Means comparison, on the Customers page (cross-checked with Pandas)
- [x] Snapshot builder with leakage tests (`scripts/check_snapshots.py`)
- [x] Two churn models, evaluation report ([CHURN_EVALUATION.md](CHURN_EVALUATION.md)), reasons and display gate

**Phase 7**
- [x] Baselines, candidates and rolling backtests (whole business, categories and products; [FORECAST_EVALUATION.md](FORECAST_EVALUATION.md))
- [x] Forecast page with uncertainty ranges (Demand and Products tabs)
- [x] Reorder point, safety stock, stockout and overstock alerts

**Phase 8**
- [x] Pricing page (a tab on Products: break-even price, room to cut, discount, price sensitivity)
- [x] Seven recommendation types from the brief (Advice page)
- [x] Conflict handling; accept and dismiss with history

**Phase 9**
- [x] Marketplace page showing "Not connected" or "CSV import", never a simulated connection
- [x] Check of real API access and terms for each marketplace ([MARKETPLACE_ACCESS.md](MARKETPLACE_ACCESS.md))
- [x] CSV, Excel and PDF exports, protected against spreadsheet formula injection
- [x] Profile, organization, members and thresholds (members in migration 0006; stock thresholds saved per business in migration 0007)

**Phase 10**
- [x] Security and dependency review ([SECURITY_REVIEW.md](SECURITY_REVIEW.md))
- [x] Load test with the 50,000-order dataset ([LOAD_TEST.md](LOAD_TEST.md))
- [ ] Deployment, backups and user guide

---

## 12. Acceptance criteria

### 12.1 Phase 1: Foundation

**Goal:** the frontend, backend and database run together on a development laptop, with tests and documentation.

**Not included:** sign-in, business tables, charts, KPIs, imports, machine learning.

| # | Criterion | Checked by |
|---|---|---|
| F1 | The frontend and backend start with one command | `.\dev.cmd` |
| F2 | `GET /api/v1/health` returns `ok` | Tests and browser |
| F3 | `GET /api/v1/health/database` returns `ok` with the real database | Browser |
| F4 | The home page shows when the backend is down, and its retry works | Manual check |
| F5 | Every error has the same format and hides its internal cause | Tests |
| F6 | Backend tests and the frontend lint check pass | `pytest`, `npm run lint` |
| F7 | No secret file is tracked by Git | `git ls-files` |
| F8 | Setup, architecture and environment variables are documented | Review |

### 12.2 Phase 2: accounts and tenant isolation

| # | Criterion | Checked by |
|---|---|---|
| A1 | A new user can sign up, create an organization and reach the dashboard | Playwright |
| A2 | Signed-out visitors to any dashboard page go to sign-in | Playwright |
| A3 | Missing, expired, wrongly signed or wrong-audience tokens return 401 | Backend tests |
| A4 | User A cannot read or change organization B's rows through the API **or** by direct SQL using the app's database role | Isolation tests |
| A5 | The app's database role does not own the tables and cannot bypass row-level security | Automated database check |
| A6 | Two users' requests over one pooled connection never see each other's identity | Concurrency test |
| A7 | No secret key appears in the frontend build or Git history | Automated scan |
| A8 | Layout works at 375 px and 1440 px, and by keyboard alone | Playwright and manual check |
| A9 | Every visible button and link does something | Manual check |
| A10 | Linting, type checks, tests and both builds pass in GitHub Actions | CI |

---

## 13. Main risks

| Risk | Response |
|---|---|
| Demo results mistaken for real performance | Permanent label and evaluation notes (2.4) |
| Row-level security silently bypassed | Restricted role and checks A4 to A6 |
| Wrong profit figures | Written definitions, worked example, second independent calculation |
| Marketplace API access refused or limited | CSV import remains a complete route on its own |
| AI-generated code drifts from the plan | One phase at a time; CI must pass; KPI definitions change here first |
| Scope too large for the time available | Phase 5 is a complete stopping point |

---

## Sources

Checked 16/12/2026 from search extracts. Re-check the marketplace items before building any integration.

1. Unicommerce, selling on Blinkit: https://unicommerce.com/blog/how-to-sell-on-blinkit-seller-onboarding-guide-2026/
2. Base, Blinkit seller and vendor routes: https://base.com/en-IN/blog/?p=24061
3. eChai, Blinkit and Zepto models: https://echai.ventures/d2c/d2c-quick-commerce/blinkit-now-buys-stock-from-brands-instead-of-listing-it-what-changes-for-my-brand
4. Inc42, Zepto revenue: https://inc42.com/?p=568649
5. Amazon SP-API, order personal data: https://developer-docs.amazon.com/sp-api/docs/access-orders-pii
6. TaxGuru, Lok Sabha reply on garment GST: https://taxguru.in/?p=1009780
7. CAclubindia, garment GST effective date: https://www.caclubindia.com/news/gst-rate-on-apparel-rationalised-18-percent-tax-for-garments-above-rs-2500-25945.asp
8. Supabase, signing keys and API key timeline: https://supabase.com/blog/jwt-signing-keys
