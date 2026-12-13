# ERP-Veritas

ERP for Veritas Trims, a manufacturer of buttons, tapes, elastics, labels and other apparel trims. It runs the
work from customer order to dispatch: sales orders, production and job cards, raw materials, inspection,
packing, finished stock and rework, dispatch, and invoice drafts for Tally, with role-based access, a full audit
trail, alerts and a management dashboard.

Tally remains the system of record for invoices and payments: the ERP prepares invoice drafts, someone keys them
into Tally and records the Tally number back, and the ERP tracks due dates and paid/unpaid.

## Stack

- **Backend**: Python 3.13, Django 6, Django REST Framework, JWT in http-only cookies; SQLite locally, PostgreSQL
  planned.
- **Frontend**: Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4.

## Repository

```
backend/    Django project (one app per business area) and management commands
frontend/   Next.js app
docs/       Architecture, workflows, onboarding, naming, generated ER diagrams / schema / API reference
scripts/    Utility scripts (empty for now)
infra/      Deployment templates (later)
CLAUDE.md   Project handover: owner decisions, business rules, status of every stage, roadmap
```

## Quick start

```powershell
cd backend
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
venv\Scripts\python.exe manage.py migrate
venv\Scripts\python.exe manage.py seed_dev_users
venv\Scripts\python.exe manage.py runserver 8000
```

```powershell
cd frontend
npm install
npm run dev
```

The frontend needs `frontend/.env.local` with `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`. Full setup,
checks and working rules: [docs/developer-onboarding.md](docs/developer-onboarding.md).

## Documentation

See [docs/README.md](docs/README.md). The ER diagrams, schema and API reference are generated from the code
(`python manage.py generate_docs`), so they always match it.

## Contributing

- Work on a branch; `main` holds reviewed work.
- Before committing, run the checks in [docs/developer-onboarding.md](docs/developer-onboarding.md) §5
  (tests, migrations, generated files, TypeScript, ESLint, build).
- Do not change frozen modules (CLAUDE.md §24) without a demonstrated defect and owner approval.
