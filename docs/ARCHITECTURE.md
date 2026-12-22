# Architecture

This page describes what exists today, early in Phase 2. The full target design is in section 3 of the [implementation plan](IMPLEMENTATION_PLAN.md).

## How a request travels

```
Browser
   |  http://localhost:3500
   v
Next.js frontend
   |  forwards /api/v1/... to the backend
   v
FastAPI backend   http://127.0.0.1:8500
   |  encrypted connection, session pooler
   v
PostgreSQL on Supabase (Mumbai)
```

The browser talks only to the Next.js address. Next.js forwards every `/api/v1/` request to the backend, so the two do not need cross-origin (CORS) settings. The rule is in `frontend/next.config.ts`.

## Backend

| File | Job |
|---|---|
| `app/main.py` | Creates the app and defines the two health checks |
| `app/core/config.py` | Reads and checks settings. The server refuses to start if one is missing or wrong. |
| `app/core/database.py` | Keeps up to 5 reusable database connections |
| `scripts/migrate.py` | Applies new files from `database/migrations`, once each |
| `scripts/setup_app_login.py` | Creates the backend's limited database login |
| `scripts/check_security.py` | Checks on the real database that organizations stay separate |
| `app/core/auth.py` | Checks login tokens and finds out who is asking |
| `app/api/v1/accounts.py` | The signed-in user's name and organizations |
| `app/core/errors.py` | Gives every request an ID and every error the same format |

### Error format

```json
{
  "code": "not_found",
  "message": "Not Found",
  "details": [],
  "request_id": "794d5ba1-6803-4359-bb0a-fde88f85a049"
}
```

The same ID is sent in the `X-Request-ID` response header. For an unexpected crash, the ID is also written to the server log next to the real cause, which the user never sees.

## Frontend

| File | Job |
|---|---|
| `src/app/layout.tsx` | Font and page title shared by every page |
| `src/app/page.tsx` | Home page |
| `src/app/globals.css` | Colours. Change a colour here and it changes everywhere. |
| `src/components/backend-status.tsx` | Shows whether the backend is running, with a retry button |

## Signing in

1. Supabase checks the user's password and gives the browser a signed login token.
2. The browser sends that token with each request.
3. `app/core/auth.py` checks the signature with Supabase's public keys, and checks that the token has not expired and was issued for this project.
4. A route that needs a user takes a `CurrentUser` argument. Without a valid token, the answer is always 401.

The app never sees or stores passwords.

## Keeping organizations separate

The database itself decides which rows a user may see, so a mistake in one API route cannot show another organization's data.

1. The backend connects as `app_api`. This login owns no tables and must obey the database's row-level security policies.
2. `user_session(user_id)` in `app/core/database.py` opens a transaction and tells the database who is asking.
3. The policies in `0001_accounts.sql` return only rows from that user's organizations. With no user set, no rows are returned.
4. The user ID ends with the transaction, so the next request on the same connection cannot inherit it.

The owner login, `postgres`, can bypass these policies. Only the scripts use it.

## Rules for new code

1. The frontend shows numbers. It never calculates business metrics.
2. Business data reaches the browser only through the backend, never directly from Supabase.
3. Secrets stay in `backend/.env`. A variable starting with `NEXT_PUBLIC_` is visible to everyone who opens the site.
4. Synthetic data is always labelled as synthetic.
5. Each change is tested before it is committed.
6. Every table with business data has row-level security and a check in `check_security.py`.

## Known limits

- **No sign-in page yet.** The backend can check logins, but there is no page to create one. Do not put the app online in this state.
- **One database serves development.** Create a separate Supabase project before real customers use the app.
