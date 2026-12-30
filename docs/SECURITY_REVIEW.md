# Security and dependency review

Phase 10, step 1. Reviewed on 30 December 2026. Repeat it before each release and whenever
a dependency changes.

## How to repeat this review

From `backend` (with the virtual environment):

```
.\.venv\Scripts\python.exe -m pip install pip-audit
.\.venv\Scripts\python.exe -m pip_audit -r requirements.txt -r requirements-dev.txt
.\.venv\Scripts\python.exe -m scripts.check_security
.\.venv\Scripts\python.exe -m pytest -q
```

From `frontend`:

```
npm.cmd audit --omit=dev
npm.cmd audit
```

From the project root, check that no secret was ever committed:

```
git ls-files | Select-String "\.env"
git log --all -p | Select-String "sb_secret_|service_role|postgresql://[^ ]*:[^ ]*@"
```

The first should list only `.env.example` files; the second should find nothing.

## Results

### Dependencies

| Where | Finding | Risk for DataKart | Action |
|---|---|---|---|
| Backend | `pillow` 13.0.0, CVE-2026-137940: a crafted TIFF can crash `ImageMath` divide or modulo. Pillow comes in with `reportlab` (PDF exports). | None found: DataKart never opens uploaded images and never uses `ImageMath`. Uploads are CSV and Excel only. | No fixed version yet. Upgrade Pillow when one is released, then run pip-audit again. |
| Frontend | `minimatch` (moderate): slow pattern compiling. It comes only with ESLint. | None in the running app: `npm audit --omit=dev` finds 0 problems. | `npm audit fix`, then `npm run build` and `npm run lint`. |

### Sign-in and permissions

| Check | Result |
|---|---|
| Login tokens | The signature is checked with Supabase's public keys. Only ES256 and RS256 are accepted. `exp`, `sub`, `aud` and `iss` are required, with 10 seconds of leeway for clock differences. The backend holds no signing secret. |
| A wrong computer clock | If the server clock is wrong by more than 10 seconds, every login is refused with 401 (found in Phase 9). Servers must keep their clock in sync (NTP). Hosting providers do this. |
| Business separation | Every table has row-level security. The backend uses a limited database login (`app_api`) that must obey it. `check_security` runs 45 checks against the real database, including that one business cannot read, add to, change or join another's data. |
| Roles | Imports, members, the business name and stock settings: owners and admins. Exports and advice decisions: owners, admins and analysts. Viewers only read. The database enforces each rule as well as the API. |

### Secrets

- No secret key, password or database address is in the code. `backend/.env` and
  `frontend/.env*` are ignored by git; only `.env.example` files are committed.
- The browser gets only the Supabase address and the **publishable** key, which are meant to be
  public. The database password exists only in `backend/.env` and, after deployment, in the
  host's secret settings.

### Uploads and exports

- Uploads: at most 5 MB and 20,000 rows. Only `.csv` and `.xlsx`. Every row is checked; rows
  with problems are not saved and are listed with the reason. A preview saves nothing, and if
  saving fails partway, nothing from that file is kept.
- Exports: text starting with `=`, `+`, `-`, `@`, tab or return gets a leading apostrophe, so a
  spreadsheet never runs it as a formula. Viewers cannot export.

### Added in this step

| Change | Why |
|---|---|
| Safety headers on every API answer: `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` (`backend/app/core/security.py`) | A browser never guesses another file type, the API cannot be framed, and business data is never kept by shared caches. |
| Safety headers on every page: Content-Security-Policy, `nosniff`, `X-Frame-Options: DENY`, Referrer-Policy, Permissions-Policy, HSTS (`frontend/next.config.ts`); `X-Powered-By` removed | Pages cannot be framed (clickjacking), cannot load plugins, and can only send data to this site and Supabase. HSTS keeps browsers on https once the site is deployed. |
| `/docs`, `/redoc` and `/openapi.json` switched off when `ENVIRONMENT=production` | The full list of endpoints is not published. They stay on while building. |
| Unexpected errors are logged with their full traceback (server log only) | Problems can be found from the request ID a user reports. Users still see only a general message. |

**Known trade-off:** the Content-Security-Policy allows inline scripts (`'unsafe-inline'`),
because Next.js adds small inline scripts. Removing it needs a fresh nonce on every page, which
turns off the cached, pre-rendered pages. The other rules still apply. Revisit after deployment.

## Still to do (later Phase 10 steps)

1. **Rate limits** on sign-in (Supabase settings) and on the API (at the host or a proxy in front
   of it), above all for imports and exports.
2. **https only** with the custom domain, and the backend reachable only by the frontend if the
   host allows it.
3. **Supabase settings:** email confirmation on, minimum password length, leaked-password
   protection if the plan has it.
4. **Backups** and a tested restore.
5. **GitHub:** confirm the repository is private; turn on Dependabot alerts and secret scanning.
6. Delete the old, unused Frankfurt Supabase project.
7. If the database password was ever pasted anywhere (chat, screenshot, email), change it in
   Supabase and update `backend/.env`.
