# DataKart

Sales analytics for clothing businesses that sell on Amazon, Flipkart, Meesho, Myntra, Blinkit and Zepto.

**Status: Phase 8 complete (pricing and recommendations).** People can create an account, set up their business, upload products and orders from CSV or Excel files, and see sales, profit, returns and costs on the Overview and Sales pages, product lists and scores on the Products page, each product's own page, category trends on the Categories page, customer segments and churn risk on the Customers page, and demand forecasts for the business, each category and each product, with reorder points and stock alerts, on the Forecast page, pricing on the Products page, and recommendations with accept, dismiss and history on the Advice page. No marketplace is connected yet. The first version will use synthetic demo data and CSV or Excel files.

## What you need

- Windows 10 or 11
- Node.js 22
- Python 3.13
- Git
- A free [Supabase](https://supabase.com) project

## First-time setup

Run these in PowerShell from the `marketmind-ai` folder.

**1. Backend**

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
cd ..
```

Open `backend\.env` and replace the `MIGRATION_DATABASE_URL` value, and set `SUPABASE_URL` to your project's address. For the first value, in Supabase, go to **Connect > Direct > Session pooler**, copy the connection string, and put your database password in place of the placeholder, including its square brackets.

If the password contains characters such as `@`, `#`, `/` or `%`, percent-encode them.

Then create the tables and the backend's own limited login:

```powershell
cd backend
.\.venv\Scripts\python.exe -m scripts.migrate
.\.venv\Scripts\python.exe -m scripts.setup_app_login
.\.venv\Scripts\python.exe -m scripts.check_security
cd ..
```

The last command must end with `All checks passed.`

**2. Frontend**

```powershell
cd frontend
npm.cmd install
Copy-Item .env.example .env.local
cd ..
```

In `frontend\.env.local`, put your project address and the `sb_publishable_` key from Supabase **Connect**.

In Supabase, under **Authentication > URL Configuration**, set **Site URL** to `http://localhost:3500` and add `http://localhost:3500/**` to **Redirect URLs**.

## Load demo data (optional)

From the `marketmind-ai` folder, after you have signed up and created a business:

```powershell
.\backend\.venv\Scripts\python.exe data\generator\generate.py
cd backend
.\.venv\Scripts\python.exe -m scripts.load_demo_data "Your business name"
cd ..
```

Use a business that has no real data. Add `--replace` to load the demo data again.

## Import your own data

Sign in, open **Import data**, download a template, fill it in, and upload products first, then orders. Every file is checked before anything is saved, and uploading the same file twice does not create duplicates. Columns with customer names, phone numbers, emails or addresses are removed and never saved.

A business that holds demo data does not accept real uploads. Use a separate business for real data.

## Run the app

```powershell
.\dev.cmd
```

This opens one window for the backend and one for the frontend. Close both windows to stop the app.

| Address | What it shows |
|---|---|
| http://localhost:3500 | The app |
| http://127.0.0.1:8500/docs | API documentation |
| http://127.0.0.1:8500/api/v1/health | Whether the backend is running |
| http://127.0.0.1:8500/api/v1/health/database | Whether the database can be reached |

## Run the checks

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
cd ..\frontend
npm.cmd run lint
cd ..
```

The backend tests use a fake database address, so they cannot change real data.

After any change to the database rules, also run `.\.venv\Scripts\python.exe -m scripts.check_security` in `backend`. It checks on the real database that organizations cannot see each other's data, and saves nothing.

After any change to how numbers are calculated, run this in `backend`, with the name of the business that holds the demo data:

```powershell
.\.venv\Scripts\python.exe -m scripts.cross_check_sales "Business name"
```

It recalculates every dashboard number with Pandas, checks the worked example from the plan, and saves nothing.

Before training the churn model, run `.\.venv\Scripts\python.exe -m scripts.check_snapshots "Business name"` in `backend`. It builds the monthly customer snapshots and checks that no future data leaks into them. Then `.\.venv\Scripts\python.exe -m scripts.churn_report "Business name" --save` trains the model and writes `docs/CHURN_EVALUATION.md`.

To test the demand forecast models, run `.\.venv\Scripts\python.exe -m scripts.forecast_report "Business name" --save` in `backend`. It runs the rolling backtests for the whole business, each category and each product, and writes `docs/FORECAST_EVALUATION.md`.

## Change the database

Add a new numbered file in `database/migrations`, such as `0002_products.sql`, then run `.\.venv\Scripts\python.exe -m scripts.migrate` in `backend`. Never edit a file that has already been applied.

## Environment variables

| Variable | Where | Required | Purpose |
|---|---|---|---|
| `APP_NAME` | `backend/.env` | No | Name shown in the API documentation |
| `ENVIRONMENT` | `backend/.env` | Yes | `development`, `test` or `production` |
| `DATABASE_URL` | `backend/.env` | Yes | Limited login used by the backend. Written by `setup_app_login`. **Secret.** |
| `MIGRATION_DATABASE_URL` | `backend/.env` | For scripts | Owner login from the Supabase session pooler. Never put it on a web server. **Secret.** |
| `SUPABASE_URL` | `backend/.env` | Yes | Project address, such as `https://abc123.supabase.co`. Not a secret. |
| `NEXT_PUBLIC_SUPABASE_URL` | `frontend/.env.local` | Yes | Project address. Not a secret. |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | `frontend/.env.local` | Yes | Key starting `sb_publishable_`. Not a secret. Never use an `sb_secret_` key here. |
| `BACKEND_URL` | `frontend/.env.local` | No | Backend address. Default: `http://127.0.0.1:8500` |

Git ignores `.env` files. Never put a real password in `.env.example`, in code or in a chat.

## Folders

| Folder | Contents |
|---|---|
| `frontend/` | Next.js website |
| `backend/` | FastAPI server and its tests |
| `database/` | Database migrations |
| `data/` | Synthetic demo data and import templates (Phase 2) |
| `ml-engine/` | Machine learning jobs (Phase 6) |
| `tests/` | Tests that cover the whole app (Phase 2) |
| `docs/` | Project documentation |

## Common problems

| Message | Fix |
|---|---|
| `WinError 10013` or "address already in use" | Another window may already be running the server. Close it and try again. |
| `No such file or directory` or "path does not exist" | Check that PowerShell is in the folder the command expects. |
| `Field required` for `database_url` | `DATABASE_URL` is missing from `backend\.env`. Run `scripts.setup_app_login`. |
| `password authentication failed` | The password in `MIGRATION_DATABASE_URL` is wrong or belongs to another Supabase project. If only the backend fails, run `scripts.setup_app_login` again. |
| "Backend is not responding" on the home page | Start the backend, then press **Check again**. |

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Tech stack](docs/TECH_STACK.md)
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [How the numbers are calculated](docs/METRICS.md)
