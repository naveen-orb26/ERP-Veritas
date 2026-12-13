# Developer onboarding

Setting up, running, testing and releasing ERP-Veritas on Windows (the commands work the same elsewhere with
`venv/bin/python`). Read [`../CLAUDE.md`](../CLAUDE.md) first: it holds the business rules, owner decisions
and the frozen modules you must not change without approval.

## 1. Prerequisites

- Python 3.13
- Node.js 22
- Git

## 2. Backend

```powershell
cd backend
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe manage.py migrate
venv\Scripts\python.exe manage.py seed_dev_users
venv\Scripts\python.exe manage.py runserver 8000
```

- `seed_dev_users` creates `admin@veritas.test`, `board@veritas.test`, `manager@veritas.test` and
  `staff@veritas.test` with generated passwords written to `backend/dev_test_users.local.json` (git-ignored).
  It refuses to run with `DEBUG` off.
- The SQLite database is `backend/db.sqlite3` (git-ignored). Back it up before migrations that change data:
  `python manage.py backup_db` copies it to `backend/backups/` (git-ignored).
- After a fresh database, fill in **Settings → Company** (GST state, GSTIN, addresses, payment reminder days,
  financial year start month) before creating orders or purchase orders.

### Settings read from the environment

| Variable | Default | Purpose |
|---|---|---|
| `AUTH_COOKIE_SECURE` | true when `DEBUG` is off | Mark auth cookies HTTPS-only |
| `LOGIN_MAX_FAILURES_PER_EMAIL` | 5 | Failed sign-ins before an account is locked |
| `LOGIN_MAX_FAILURES_PER_IP` | 20 | Failed sign-ins before an address is locked |
| `LOGIN_LOCKOUT_SECONDS` | 900 | Lock duration |

`DEBUG`, `SECRET_KEY` and `ALLOWED_HOSTS` are still set in `core/settings.py` for development; they must move to
the environment before any shared deployment (see [architecture-overview.md](architecture-overview.md) §5).

## 3. Frontend

```powershell
cd frontend
npm install
```

Create `frontend/.env.local` (git-ignored):

```
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

```powershell
npm run dev
```

Open <http://localhost:3000> and sign in with one of the seeded users.

Next.js 16 differs from older versions: read `node_modules/next/dist/docs/` before using an unfamiliar API
(for example `proxy.ts` replaces `middleware.ts`, and page `params`/`searchParams` are Promises).

## 4. Useful management commands

| Command | What it does |
|---|---|
| `seed_dev_users` | Local test users (development only) |
| `backup_db` | Copy the SQLite database to `backups/` |
| `check_stock_integrity` | Verify every raw-material stock row equals its ledger |
| `refresh_alerts` | Re-check low stock, job card shortages and payment due/overdue |
| `generate_api_types [--check]` | Write `frontend/lib/api/generated-types.ts` from the serializers |
| `generate_docs [--check]` | Write `docs/er-diagrams.md`, `docs/erp-schema.md`, `docs/api-contracts.md` |

`backend/manual_phase3*.py` and `verify_phase2_1.py` are old standalone scripts that write to whatever database
they are pointed at: run them only against a throwaway database.

## 5. Checks before every commit

```powershell
cd backend
venv\Scripts\python.exe manage.py check
venv\Scripts\python.exe manage.py makemigrations --check --dry-run
venv\Scripts\python.exe manage.py test
venv\Scripts\python.exe manage.py generate_api_types --check
venv\Scripts\python.exe manage.py generate_docs --check
cd ..\frontend
npx tsc --noEmit
npx eslint .
npm run build
```

All must pass: tests green, no pending migrations, generated files current, TypeScript and ESLint with 0
problems, and a successful build. If you changed a serializer, re-run `generate_api_types`; if you changed a
model, serializer, view or URL, re-run `generate_docs`.

## 6. Working rules

- Business rules belong on the backend; the frontend shows backend values.
- Use transactions for multi-step stock and money operations; raw-material stock changes only through
  `inventory/stock.py move_stock()`.
- Every API write is audited automatically; services that write outside a request call
  `activity_log.utils.log_activity`.
- New screens with prices must respect roles: staff never see prices (the API strips them; the UI should not
  rely on them being present).
- Work on a branch; never commit secrets, databases, `node_modules`, `.next` or `venv`.
- Frozen modules (CLAUDE.md §24) change only for a demonstrated defect with owner approval.
