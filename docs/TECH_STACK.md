# Tech stack

## Installed now

| Part | Tool | Version | Why |
|---|---|---|---|
| Frontend | Next.js | 16.5.2 | Pages, routing and forwarding requests to the backend |
| Frontend | React | 19.3.1 | Builds the interface from components |
| Frontend | TypeScript | 5 | Catches mistakes before the code runs |
| Frontend | Tailwind CSS | 4.3.3 | Styling |
| Frontend | ESLint | 10 | Finds common code problems |
| Backend | Python | 3.13 | Also used later for analytics and machine learning |
| Backend | FastAPI | 0.168.1 | API with automatic documentation |
| Backend | Pydantic | 2.14.4 | Checks data going in and out |
| Backend | pydantic-settings | 2.16.4 | Reads settings from `.env` |
| Backend | Uvicorn | 0.57.0 | Runs the API |
| Backend | SQLAlchemy | 2.1.10 | Database queries and connection pool |
| Backend | psycopg | 3.3.10 | PostgreSQL driver |
| Tests | pytest | 9.2.0 | Backend tests |
| Tests | httpx2 | 2.18.1 | Calls the API inside tests |
| Database | PostgreSQL on Supabase | Managed by Supabase | Hosted database, with sign-in added in Phase 2 |
| Frontend | Recharts | 3.11 | Charts, first used in Phase 4 |
| Frontend | Lucide Icons | 1.94 | Icons, first used in Phase 2 |

**Stay on TypeScript 5.** When checked on 16/12/2026, TypeScript 7 was not supported by tools this project plans to use.

## Added later

| Tool | Phase | Purpose |
|---|---|---|
| Supabase Auth | 2 | Sign-in |
| Supabase CLI | 2 | Database migrations |
| Pandas, NumPy | 2 | Demo data and calculation checks |
| openpyxl | 3 | Excel imports |
| Recharts | 4 | Charts |
| Lucide Icons | 2 | Icons for the sidebar |
| scikit-learn | 6 | Customer segments and churn |
| XGBoost, statsmodels | 7 | Demand forecasts |

## Where versions are fixed

- Backend: `backend/requirements.txt` and `backend/requirements-dev.txt`
- Frontend: `frontend/package.json` and `frontend/package-lock.json`

Update one package at a time, then run every check in the README.
