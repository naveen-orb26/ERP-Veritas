# Architecture overview

How ERP-Veritas is built, as of 13 Dec 2026. Business rules and owner decisions live in
[`../CLAUDE.md`](../CLAUDE.md); the data model in [erp-schema.md](erp-schema.md) and
[er-diagrams.md](er-diagrams.md); every endpoint in [api-contracts.md](api-contracts.md).

## 1. Shape of the system

```mermaid
flowchart LR
    U[Browser] -->|pages| N[Next.js 16 frontend<br/>App Router, React 19]
    N -->|server components:<br/>authenticatedFetch| A[Django REST API<br/>/api/...]
    U -->|client components:<br/>fetch with credentials| A
    A --> D[(SQLite now<br/>PostgreSQL later)]
    A --> M[media/<br/>product images]
    T[Tally] -. invoice numbers and<br/>payments keyed by hand .- U
```

- **Backend**: Django 6 + Django REST Framework, one Django app per business area, all business rules on the
  server. SQLite for local development; the code is kept database-agnostic for PostgreSQL (decision D13).
- **Frontend**: Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4. Server components fetch with the
  user's cookie; client components call the API from the browser. The frontend shows backend values and never
  re-implements business rules.
- **Tally** is the system of record for invoices and payments (D1, D11). The ERP prepares invoice drafts; a person
  keys them into Tally and records the Tally number back. There is no automatic Tally link.

## 2. Backend apps

| Area | Apps | Responsibility |
|---|---|---|
| Access | `users`, `authentication`, `core` | Users and roles (admin screen `/users`), sign-in (JWT cookies, failed-attempt limit), role permissions, price-hiding renderer, shared settings |
| Masters | `company`, `customers`, `product_master`, `vendors`, `raw_materials` | Company profile (owner + admin approval), setup checklist, customers (credit days required), products (SR numbers), vendors, raw materials and their sources (SM codes) |
| Development | `sampling`, `recipes` | Development samples and their raw-material recipes |
| Sales | `sales` | Sales orders and lines: the commercial source of truth (targets, surplus/shortage decisions, fulfilment) |
| Production | `production` | Production requests, job cards, batches and stages, job card materials (scaling, store issue/return) |
| Quality and packing | `packing` | Inspection, rejection → scrap, packets |
| Finished stock | `finished_stock` | Stock packets, allocation to orders, reserved-stock packing, rework |
| Dispatch | `dispatch` | Prepare → confirm → deliver, partial and multiple dispatches |
| Invoicing | `invoicing` | Tally invoice drafts, due dates, paid/unpaid marking (P1-B1 payment records exist but are unused) |
| Purchasing and stores | `purchases`, `grn`, `inventory` | Purchase orders, goods receipts, stores and the raw-material stock ledger |
| Monitoring | `alerts`, `activity_log`, `dashboard` | Alert centre, audit trail of every write, board/admin analytics |
| (empty) | `reporting` | Kept registered; its old views were removed (replaced by `dashboard`) |

## 3. Cross-cutting pieces

### Authentication
- `POST /api/auth/login/` checks the account's own password and sets `access_token` / `refresh_token` as
  http-only cookies (`secure` whenever `DEBUG` is off). `authentication/throttle.py` locks an account after 5
  failed attempts and an address after 20, for 15 minutes (all configurable in settings).
- The frontend's `proxy.ts` (Next.js 16 naming) and `lib/auth/require-auth.ts` send signed-out users to
  `/login`; `authenticatedFetch` redirects there when the API answers `401`.

### Roles (P2-A)
- `admin > board > manager > staff`; a higher role includes everything below it.
- `core/permissions.py` `RoleAccess`: each view declares `read_role`, `write_role` and per-action `action_roles`.
  The minimum role of every endpoint is listed in [api-contracts.md](api-contracts.md).
- `core/renderers.py` `RoleAwareJSONRenderer` removes money fields (prices, totals, GST amounts) from every
  response for staff.
- The frontend mirrors the ranks in `lib/auth/roles.ts` for menus and page gates (`requireRole`), but the backend
  is what enforces them.

### Owner + admin approval and setup (P4, D14)
- Company profile changes are requests (`company.CompanyProfileChange`): the owner (board) or an admin proposes,
  a user with the other role approves or rejects; only approved changes reach the profile.
- `GET /api/setup-status/` drives the dashboard checklist (company profile, owner and admin logins, raw material
  minimums, customer credit days).
- Users are managed by admins at `/users`; Django admin access follows the role.

### Audit (P2-B)
- `activity_log/middleware.py` records every successful API write (who, when, from where, what changed).
  Invoice drafts, payments and sign-in/out record their own, more detailed entries.
- Board/admin read it at `/activity`.

### Raw-material stock engine (P3)
- `inventory/stock.py` `move_stock()` is the only code that changes raw-material stock: atomic, row-locked,
  refuses to go below available stock, writes the immutable `StockLedger`, then re-checks alerts.
- Quantities are stored in each raw material's base unit to 4 decimal places; `raw_materials/units.py`
  converts KG/GRAM, LITRE/ML/CC and weight↔volume (per-material `kg_per_litre`).
- Inward: approved goods receipts, returns, adjustments. Outward: issue to job cards, adjustments, GRN reversal.
- `python manage.py check_stock_integrity` verifies every stock row equals its ledger.

### Alerts (P3)
- `alerts/services.py` keeps one open alert per condition (low stock, job card material shortage, payment due,
  payment overdue) with an event history. Alerts close when the condition clears (for low stock: a stock inward
  above the minimum).
- Shown in the top-bar bell and at `/alerts`; payment alerts only for managers and above.

### Analytics (P2-C)
- `dashboard/analytics.py` computes every figure from transactional records (definitions at the top of the file).
  Board/admin see it on `/`.

### Typed contracts
- `python manage.py generate_api_types` writes `frontend/lib/api/generated-types.ts` from the DRF serializers;
  `python manage.py generate_docs` writes the schema, ER and API docs. Both have `--check`.

## 4. Frontend layout

```
frontend/
  app/                 routes (App Router); page.tsx is the board/admin dashboard or the role workspace
  components/          UI by area (sales/, production/, inspection/, dispatch/, invoices/, dashboard/ ...)
  lib/api/             API clients: *-server.ts (server components), *-client.ts (browser),
                       generated-types.ts, production-types.ts, inspection-types.ts
  lib/auth/            roles and page guards
  proxy.ts             request proxy (Next.js 16 convention)
```

## 5. Deployment path

| Stage | Setup | Status |
|---|---|---|
| Local development | `runserver` + `next dev`, SQLite | Current |
| Local production-level testing | Same machine/LAN, real data, `DEBUG` off | Next (D13) |
| Cloud | AWS, PostgreSQL, S3 for files | Later |

Before any shared deployment: turn `DEBUG` off, move `SECRET_KEY` to the environment, restrict `ALLOWED_HOSTS`,
serve over HTTPS, switch to PostgreSQL (row locking is real there; SQLite only serialises writes), configure a
shared cache (Redis) if running several backend processes, and set up backups (`python manage.py backup_db`
copies the SQLite file today).
