# VERITAS TRIMS ERP (VRT)
## Consolidated Project Status, System Design, Business Rules and Remaining Implementation Roadmap

**Project:** Veritas Trims ERP  
**Repository:** `ERP-Veritas`  
**Backend:** Django + Django REST Framework  
**Frontend:** Next.js App Router, React, TypeScript, Tailwind CSS  
**Database:** SQLite for local development  
**Future deployment direction:** AWS-based deployment  
**Report date:** 12 December 2026 (code audit and replan: 12 December 2026, see §0; last updated 13 December 2026)  
**Purpose:** Complete development handover and implementation reference

---

# 0. CODE AUDIT AND OWNER DECISIONS — 12 DECEMBER 2026 (READ FIRST)

This section was written after a full read of the actual code. Where it conflicts with older text further down, **this section and the code win**. `docs/` was rewritten from the code on 13 Dec 2026: the ER diagrams, schema and API reference are generated (`python manage.py generate_docs`) and match the code; start at `docs/README.md`.

## 0.1 Owner Decisions (binding)

- **D1 — Tally is the system of record for invoices and payments.** The ERP does not issue invoices. It produces **invoice drafts** automatically from dispatches; a person keys each draft into Tally by hand and records the Tally invoice number/date back in the ERP. There is no Tally integration.
- **D2 — Rate is fixed on the Sales Order line.** On a draft, only quantity is adjustable, and only within the dispatched-but-not-yet-invoiced quantity. Excess or short quantities relative to the order are already captured by what was actually dispatched (with Option A approval for excess).
- **D3 — Payments are not tracked in the ERP for now.** The P1-B1 payment backend stays in place but unused; no payment UI is built. A payment module may be added later.
- **D4 — Everything operational is logged in the ERP** (sales, quantities, production, inspection, packing, stock, dispatch, invoice drafts) and should be available as analytics at "fingertips" level.
- **D5 — Analytics and management data are visible only to `board` and `admin`.**
- **D6 — Hierarchical role control (approved 12 Dec 2026).** Roles: `admin` > `board` > `manager` > `staff`. Admin: everything incl. user management (admin only). Board: monitors statistics and company performance (plus everything a manager can do). Manager: most decisions (approvals incl. PO approval, prices, orders, invoice drafts). Staff: full data entry across operations; no analytics and no prices. Matrix in §17 P2-A.
- **D7 — Invoice PDF is produced by Tally.** (Credit terms and payment reminders were re-opened on 13 Dec 2026, see D11.)
- **D8 — Goods receipt (13 Dec 2026).** A GRN adds stock only when a manager explicitly approves it (DRAFT → APPROVED); stock is matched by the material source (SM code) and store. Approved GRNs can be cancelled only while their stock is unused. `SalesOrder` resume → `DRAFT` is intended: re-approval is explicit.
- **D9 — Raw material stock control (13 Dec 2026).** Each raw material has a **minimum stock** (alert threshold: alert when total store stock ≤ it) and an **MOQ** (`reorder_quantity`, the quantity to order when restocking); both required on create, editable anytime. Alerts stay open in the notification centre until a stock inward lifts the material above its minimum (later: live PO status).
- **D10 — Job card materials (13 Dec 2026).** Lines are copied exactly from the recipe; an employee changes one material by +/- quantity or +/- %, and every other line scales in proportion. The store quantity per material is shown in its stock unit (KG↔GRAM, LITRE↔ML/CC automatic; weight↔volume via `kg_per_litre` on the raw material). Issue from store is pre-filled FIFO across vendors/stores and the store person may change the split. Shortages are alerted.
- **D11 — Payments are semi-automatic (13 Dec 2026, amends D3/D7).** Tally still accounts invoices and payments. The ERP keeps customer credit days, computes due dates, raises due/overdue reminders, and a manager marks each Tally invoice paid or unpaid by hand.
- **D12 — No hardcoded business data.** Company details, GST state, credit days, reminder window, minimum stock and MOQ all come from masters.
- **D14 — Setup data and owner + admin approval (13 Dec 2026).** Board and admin see a setup checklist (dashboard) until the company profile, an owner (board) login and an admin login, raw material minimum stock and customer credit days are complete. **Company profile changes need both the owner (board) and an admin**: one proposes from their own login, a user with the other role approves or rejects from theirs; nothing changes until approved (`company.CompanyProfileChange`). Customer credit days are required when a customer is created (0 = advance). User management is admin only, in the ERP (`/users`).
- **D13 — Deployment.** Local production-level testing first; AWS later. Keep code database-agnostic (PostgreSQL target). Production planning (machines, capacity) is deferred until machine data exists.

## 0.2 Verified State of the Code

- Baseline (before P1-T1): Django check clean, no pending migrations, 147 backend tests pass, `tsc --noEmit` clean.
- After P1-T1: **160 backend tests pass** (147 + 13 in `invoicing/tests_tally_drafts.py`), `tsc` clean, ESLint clean on changed files, `npm run build` succeeds. The test run no longer touches the dev DB.
- After the dispatch-continuity fix (12 Dec 2026): **163 backend tests pass** (+3 in `dispatch/tests.py`), `tsc` clean, `npm run build` succeeds. `components/dispatch/dispatch-form.tsx` had 13 pre-existing ESLint errors (`any`, setState in effect); fixed 13 Dec 2026 at the owner's request (types and a deferred effect only, no behaviour change).
- After the sign-in fix (13 Dec 2026): **193 backend tests pass** (+7 in `authentication/tests.py`).
- After P2-A (12 Dec 2026): 175 tests. After P2-B activity log (13 Dec 2026): **186 backend tests pass** (+11 in `activity_log/tests.py`), `tsc` clean, ESLint clean on new files, `npm run build` succeeds (route `/activity`). Dev DB backup before P2-B: `backend/backups/db_before_activity_log_2026-12-13_*.sqlite3`.
- **13 Dec 2026 — stock, materials, payments (commits `daf8a4d`…`4d0ca40`): 240 backend tests pass**, `tsc` clean, `npm run build` succeeds (routes `/alerts`, `/invoices`, `/settings/company`). Browser-verified: job card scale +1 KG (+50%) preview and save, FIFO issue 3 KG (stock 164 → 161), return 3 KG, register mark-in-Tally → overdue → mark paid, customer credit days edit. Dev DB backups before these stages: `backend/backups/db_before_materials_2026-12-13_*`. Test records left in the dev DB: invoice `INV-DSP-20261212-002-02` posted as Tally `TEST/OVERDUE-1` (paid 13 Dec) on test order `SO-2026-00027`.
- **13 Dec 2026 (later) — P2-C dashboard, sign-in limit, frontend clean-up (branch `p2c-analytics-dashboard`, merged to `main`): 250 backend tests pass, `tsc` clean, ESLint 0 problems (was 297), `npm run build` succeeds.** The type pass surfaced and fixed screens reading data the API never sent (see §21 item 19).
- **13 Dec 2026 — docs rewritten from the code**: `docs/` (README, architecture, workflows, onboarding, naming) by hand; ER diagrams, schema and API reference generated by `python manage.py generate_docs` (all 10 Mermaid diagrams render). Root `README.md` and `backend/requirements.txt` added/updated. Debug `print` calls removed from production/inspection views and batch stage creation.
- **Dev DB cleaned (12 Dec 2026).** Backup: `backend/backups/db_before_cleanup_2026-12-12_21-16.sqlite3`. Removed all records created by the old import-time scripts (1,228 sales orders, 36 customers, 65 products, 31 users and their production/inspection/packet/dispatch/invoice chains). Kept: sales orders `SO-2026-00001`–`00026` (customers Oneplus, Arvind; products 1–6) and their chains, all purchase/raw-material/recipe/GRN/inventory data, users `admin@example.com` and `auditor@vrt.com`. FK and integrity checks clean.
- **Local test users:** `python manage.py seed_dev_users` creates `admin|board|manager|staff@veritas.test`; passwords are generated into `backend/dev_test_users.local.json` (git-ignored). Refuses to run with `DEBUG=False`.
- **Run locally:** `.claude/launch.json` defines `backend` (runserver :8000) and `frontend` (next dev :3000).
- **End-to-end verified (12 Dec 2026):** order → production request → job card → batch (4 stages) → inspection (980 accepted / 20 rejected) → packets → dispatch #1 via API, dispatch #2 in the browser: Prepare → Confirm Dispatch → invoice draft → adjust 490→400 → Mark Entered in Tally → draft remaining 90 → Confirm Delivery. Order correctly stays `PARTIALLY_DISPATCHED` (980 of 1,000; shortage visible). No console errors. Test order `SO-2026-00027` remains in the dev DB.
- Known API quirk (not changed): `POST /api/sales-orders/` returns the input fields without `id`, and the list serializer has no `remarks`.
- Dev DB backed up to `backend/backups/db_before_tally_drafts_2026-12-12_19-25.sqlite3` (git-ignored) before applying `invoicing.0004_tally_invoice_drafts`.
- Git baseline: commit `af258c9` on branch `p1-tally-invoice-drafts`. Before it, all Phase 3A–3E / P0 / P1-B1 work and most of `frontend/lib/` had never been committed.
- `.gitignore` previously had a Python `lib/` rule that silently ignored `frontend/lib/` (all API clients). Now anchored to the repo root (`/lib/`).
- Apps that exist beyond the CLAUDE.md original list: `customers`, `product_master`, `sampling`, `recipes`, `raw_materials`, `vendors`, `purchases`, `grn`, `inventory`, `reporting`, `dashboard`, `authentication`, `users`.

## 0.3 Discrepancies Found Between Older Docs and Code

1. ~~Activity log coverage is minimal.~~ Fixed in P2-B (13 Dec 2026): every successful API write is logged, see §18.5.
2. ~~Dashboard overview was `AllowAny`, mocked and used the original quantity~~ — board/admin only (P2-A), rebuilt on real data with effective targets (P2-C).
3. ~~`reporting` views unrouted dead code~~ — removed in P2-C (the app stays registered, empty).
4. **Invoice amounts (before P1-T1)** were `dispatched qty × unit_price` only: no GST, and `agreed_excess_unit_price` ignored.
5. **Manual invoice API (before P1-T1)** bypassed the dispatched-quantity cap (item serializer did not accept `dispatch_item`), allowed invoices with no dispatch, crashed when `sales_order` was null, and let any logged-in user create/edit invoices.
6. `SalesInvoiceSerializer` **does** expose `dispatch`; the dispatch page's invoice-number prefix matching is only a fallback.
7. ~~Company state for GST hardcoded as `"Karnataka"`.~~ Fixed 13 Dec 2026: `company.CompanyProfile` (Settings → Company), also used by the sales order form.
8. `Production.generate_materials()` copies each recipe item quantity as-is (owner decision D10: copy exactly, then scale by hand on the job card; `recipe_quantity` keeps the original).
9. `SalesOrder.customer_po_id` is a bare integer with no PO model behind it.
10. A pre-existing `frontend/lib/api/invoicing-client.ts` used query filters the backend ignored and typed fields no serializer returned (corrected in P1-T1).
11. Django `SECRET_KEY` is a committed development key in `core/settings.py`; must be moved to environment config before any deployment.
12. **Dispatch action endpoints were broken (fixed in P1-T1).** `dispatch/views.py` imported `Response`/`http_status` inside the class body, so `/dispatch/{id}/dispatch/`, `/confirm-delivery/` and `/generate-invoice/` raised `NameError` (HTTP 500). Imports moved to module level.
13. **Standalone scripts were mutating the dev database (fixed).** `backend/test_phase3*.py` were plain scripts that call `django.setup()` and create records at import time. Django test discovery imported them before switching to the test DB, so every `manage.py test` wrote into `db.sqlite3` (the dev DB held ~1,254 sales orders, mostly such leftovers — cleaned 12 Dec 2026, see §0.2). Renamed to `backend/manual_phase3*.py`, then removed on 13 Dec 2026 together with `verify_phase2_1.py` and `scripts/test_*.py` (all wrote to the dev DB; covered by the real test suites; still in Git history).
14. **New dispatches skipped PREPARED in practice (fixed 12 Dec 2026, owner decision).** `DispatchSerializer.create` now always creates `PREPARED` (any client-sent status is ignored) and is atomic: one invalid item leaves no half-created dispatch. Goods ship only via "Confirm Dispatch" (`POST /api/dispatch/{id}/dispatch/`). The form button reads "Prepare Dispatch". The model default (`DISPATCHED`) is unchanged so frozen-module tests keep working; services that build dispatches directly still pass their own status.
15. Frontend dispatch page showed `{}` instead of backend error text (thrown `Error` objects were passed to a JSON-only formatter). Fixed in P1-T1.

---

# 1. PROJECT OVERVIEW

## 1.1 Business Context

Veritas Trims is an apparel trims manufacturing business producing and supplying:

- Buttons
- Labels
- Tapes
- Elastics
- Apparel accessories
- Other related garment components

The ERP is intended to digitise the operational workflow from customer order receipt to production, quality inspection, packing, finished-stock management, dispatch, invoicing and payment tracking.

The system must support both manufacturing against confirmed customer orders and production undertaken for future demand or stock.

## 1.2 Primary Objectives

1. Centralise customer, product and order information.
2. Manage production requests and manufacturing job cards.
3. Support multiple production batches for an order.
4. Track internal manufacturing stages.
5. Record quality inspection and rejected quantities.
6. Convert accepted production into traceable packets.
7. Manage packing and finished-stock availability.
8. Support stock allocation to other customer orders.
9. Handle rework without losing manufacturing provenance.
10. Support partial and multiple dispatches.
11. Generate invoices only for actual dispatched quantities.
12. Track partial payments and outstanding balances.
13. Maintain activity and operational history.
14. Provide a reliable operational interface for employees and management.

## 1.3 Development Principles

These principles govern the remaining development:

- Complete end-to-end operational workflows before building management dashboards.
- Preserve existing working modules and their business rules.
- Avoid unnecessary core-model changes.
- Do not duplicate backend business logic in the frontend.
- Validate critical business rules on the backend.
- Use transactions for multi-step inventory and financial operations.
- Maintain immutable manufacturing provenance.
- Separate physical inventory state from customer-order allocation state.
- Distinguish production, acceptance, packing, dispatch, fulfilment and invoicing.
- Use explicit approval checkpoints before freezing each development stage.
- Never assume an implementation is complete merely because code was generated; require test and integration evidence.

---

# 2. SYSTEM ARCHITECTURE

## 2.1 Technology Stack

### Backend
- Python
- Django
- Django REST Framework
- SQLite during local development
- Django ORM
- Django migrations
- Django authentication and permissions

### Frontend
- Next.js 16 App Router
- React 19
- TypeScript
- Tailwind CSS v4
- Radix UI
- Lucide icons
- Framer Motion
- Existing API integration using fetch/Axios conventions

### Future Infrastructure
- Current development remains local.
- Future production deployment is planned around AWS.
- PostgreSQL should be used for production transactional workloads, particularly operations requiring genuine row-level locking.
- AWS S3 is the planned object/file storage direction.
- Local LAN operation and backup requirements were discussed for the eventual deployment environment.

The infrastructure migration is not part of the currently authorised P1-B2 work.

## 2.2 Architectural Workflow

The accepted operational flow is:

Customer / Product Master
        ↓
Sales Order
        ↓
Production Request
        ↓
Production / Job Card
        ↓
Production Batch
        ↓
Manufacturing Stages
        ↓
Inspection / Quality Control
        ↓
Accepted Production Packets
        ↓
Packing / Stock Allocation
        ↓
Dispatch
        ↓
Sales Invoice
        ↓
Payment Recording

Additional pathways:

- Accepted surplus → Finished Stock
- Finished Stock → Allocation to another Sales Order
- Finished Stock → Rework → Inspection → New accepted packets
- Production shortage → Shortage Recovery Job Card
- Rejected production → Scrap

The workflow is not a simple linear pipeline. Stock, shortage recovery, surplus, rework and partial dispatch operate as controlled branches.

## 2.3 Application Boundaries

Django apps (13 Dec 2026; responsibilities in `docs/architecture-overview.md` §2):

- Access: `users`, `authentication`, `core`
- Masters: `company`, `customers`, `product_master`, `vendors`, `raw_materials`
- Development: `sampling`, `recipes`
- Operations: `sales`, `production`, `packing` (inspection, packets, scrap — there is no separate `inspection` app), `finished_stock`, `dispatch`, `invoicing`
- Purchasing and stores: `purchases`, `grn`, `inventory`
- Monitoring: `alerts`, `activity_log`, `dashboard`; `reporting` is registered but empty

Do not create duplicate applications or models without first inspecting the current repository.

Frontend routes (`frontend/app/`): `/` (dashboard or role workspace), `/activity`, `/alerts`, `/customers`, `/development-samples`, `/dispatch`, `/grns`, `/inspection`, `/inventory` (incl. `/inventory/ledger`), `/invoices`, `/login`, `/material-sources`, `/packing` (incl. `/packing/packets`), `/production` (requests, job cards, batches), `/products`, `/purchase-orders`, `/raw-materials`, `/sales`, `/settings/company`, `/stock` (incl. `/stock/rework`), `/vendors`, `/warehouses`.

---

# 3. MASTER BUSINESS RULES — MUST PRESERVE

These rules are more important than individual UI or API implementation choices.

## 3.1 Product Master

- Every product has a unique SR number.
- SR number identifies the product type.
- Product categories include buttons, elastics, tapes and accessories.
- Colour is mandatory.
- Product variants and sizes are represented in the product master.
- Base unit defaults to GROSS where configured.
- `units_per_base_unit` is configurable; 144 pieces per gross is a common convention, not a universal hardcoded conversion.
- Do not hardcode gross-to-piece conversion throughout the ERP.
- Product Master is a product catalogue, not a live inventory balance.

## 3.2 Production Quantity

- Planned production quantity is a target, not proof of accepted stock.
- Actual accepted quantity is established through inspection.
- Rejected quantity is not finished stock.
- A production batch can contain multiple manufacturing stages.
- Multiple batches can contribute to one Sales Order Line.
- Production quantities must be reconciled cumulatively at the Sales Order Line level where order fulfilment is involved.

## 3.3 Inspection and Rejection

- Inspection is distinct from production.
- Inspection records accepted and rejected quantities.
- Rejected units must be directed to SCRAP.
- Rejected units must never enter ordinary finished stock.
- Historical `MOVE_TO_STOCK` rejection records must be preserved and must not be deleted or rewritten.
- Rework QC follows its own stricter quantity validation rules.
- Standard batch inspection can record accepted plus rejected quantities below, equal to or above the planned quantity, depending on actual inspection results and surplus.

## 3.4 Finished Stock

- Only accepted production can generate finished stock.
- Finished stock is created from accepted surplus beyond the relevant order fulfilment requirement.
- Stock packets retain immutable manufacturing provenance.
- A stock packet allocated to a customer order is reserved but not physically dispatched.
- Stock allocation is not the same as packing or dispatch.

## 3.5 Sales Order Quantity

- Original `SalesOrderLine.quantity` remains immutable.
- Customer-approved excess may adjust the agreed fulfilment target, but the original ordered quantity and approval history must be retained.
- Customer-approved shortage waiver is separate from changing the original quantity.
- Unresolved shortage must remain visible.
- Shortage recovery production must be linked to the original order line and history.

## 3.6 Fulfilment and Dispatch

The following concepts are distinct:

- Production complete
- Inspection accepted
- Packet available
- Packet reserved
- Packet packed
- Dispatch prepared
- Dispatch confirmed
- Customer delivery confirmed
- Sales order fulfilled

`FULFILLED` must only occur after the agreed fulfilment target has actually been dispatched.

### Partial dispatch

- A customer may receive currently packed goods before the remaining production is complete.
- Multiple dispatches are supported.
- Multiple invoices are supported.
- A partial dispatch must not mark the entire order fulfilled prematurely.
- A dispatch cannot exceed physically available packed quantities.

### Hold-and-complete dispatch

- If the customer wants the entire order together, packed goods may remain physically held.
- The operator simply does not create or confirm a dispatch yet.
- Do not create a fake hold dispatch.
- Do not create a fake invoice or fulfilment event.
- Do not force shortage waiver, shortage recovery or production closure merely to represent a hold.

## 3.7 Invoice Drafts (Tally) and Payments

Tally is the system of record (see §0.1 D1–D3).

- An invoice draft can be created only from a dispatch in `DISPATCHED` or `DELIVERED`. `PREPARED` dispatches cannot be invoiced.
- Draft quantities come from actual dispatched quantities and can never exceed the dispatched-but-uninvoiced quantity of each dispatch item.
- Rate comes from the Sales Order line and is not edited on the draft. Units beyond the line's original ordered `quantity` (customer-approved excess, Option A) are billed at `agreed_excess_unit_price` (which defaults to the contracted unit price).
- GST is taken from the Sales Order line (`gst_percentage` and its CGST+SGST vs IGST split).
- A dispatch may have several drafts (e.g. after a quantity was reduced on the first one).
- Lifecycle: `DRAFT` → `POSTED_TO_TALLY` (Tally invoice number and date recorded). Only `DRAFT` can be edited or deleted.
- Invoice drafts are separate from Sales Order status and from delivery confirmation.
- Payment rules from P1-B1 remain in code (positive amount, no overpayment, customer match) but payments are not used while Tally owns them.

---

# 4. COMPLETED FOUNDATION MODULES

## 4.1 Project Foundation

**Status: COMPLETED**

- Django backend established.
- Git repository established.
- Custom email-based user authentication and role system implemented.
- Core app created.
- Django migrations and superuser setup completed.
- SQLite local development environment established.
- Next.js frontend established.
- Frontend and backend project structure established.

## 4.2 Product Master

**Status: COMPLETED**

- SR number-based product identity.
- Product name.
- Product category.
- Size/variant.
- Mandatory colour.
- Base unit.
- Units per base unit.
- Product catalogue structure.

Product Master must remain the authoritative source of product identity.

## 4.3 Customer Master

**Status: MODEL AND MIGRATION FOUNDATION COMPLETED**

Previously established design includes:

- Customer identity and vendor ID.
- Customer business details.
- Separate billing and shipping GST details.
- Contact information.
- Reference credit terms.
- Customer-level master data.

Customer Master should be inspected before any future extension. Do not assume all customer-facing UI and workflows are complete.

---

# 5. SALES MODULE

**Status: CORE WORKFLOW IMPLEMENTED; LATER BUSINESS RULES AND INTEGRATIONS APPROVED**

## 5.1 Core Responsibilities

- Sales Order creation and management.
- Customer association.
- Sales Order Line management.
- Product and quantity association.
- Order status management.
- Production linkage.
- Dispatch linkage.
- Fulfilment reconciliation.

## 5.2 Accepted Design

- Sales Order is the commercial source of truth.
- One Sales Order may have multiple production requests/job cards.
- One Sales Order may have multiple batches.
- One Sales Order may have multiple dispatches.
- One Sales Order may have multiple invoices.
- Sales Order Lines retain original ordered quantities.
- Fulfilment is determined by actual dispatch, not planned production or packing.

## 5.3 Implemented/Approved Extensions

- Agreed fulfilment target and customer approval handling.
- Surplus Option A: customer accepts additional quantity and the agreed target is updated with audit.
- Surplus Option B: excess accepted goods are retained as finished stock.
- Shortage waiver metadata and separate service.
- Outstanding shortage calculations.
- Shortage recovery Job Card service.
- Duplicate active shortage recovery prevention.
- Batch closure and reopening controls.
- Dispatch lifecycle integration.
- Partial dispatch and multi-dispatch support.

## 5.4 Important Sales Quantity Definitions

- Original ordered quantity: immutable.
- Effective fulfilment target: target after authorised waiver adjustments.
- Commercial shortage: shortage accepted/waived commercially.
- Outstanding unproduced quantity: quantity still requiring production, based on active production and fulfilment state.
- Actual fulfilled quantity: quantity genuinely dispatched.

Do not combine these into a single mutable quantity.

---

# 6. PRODUCTION MODULE

**Status: IMPLEMENTED CORE WORKFLOW; ADVANCED MATERIAL INTEGRATION REMAINS PENDING REVIEW**

## 6.1 Existing Models and Responsibilities

The production area includes:

- `ProductionRequest`
- `Product`
- `DevelopmentSample`
- `Production`
- `ProductionBatch`
- `BatchStage`

ProductionRequest supports sources:

- `SALES_ORDER`
- `PROJECTION`
- `MANUAL`

ProductionRequest statuses include:

- `PENDING`
- `IN_PROGRESS`
- `COMPLETED`
- `CANCELLED`

DevelopmentSample statuses include:

- `DRAFT`
- `UNDER_REVIEW`
- `APPROVED`
- `REJECTED`

## 6.2 Job Cards

- Production job cards are generated.
- Job card numbers follow a generated numbering convention.
- Job cards connect to Product Master.
- Planned production quantities are stored.
- Material requirements can be represented through job card material records.
- Recipe/job card material generation has been implemented using relative ratios.

## 6.3 Production Batch

Implemented:

- Batch creation.
- Automatic routing generation.
- Batch stage tracking.
- Stage start.
- Stage completion.
- Current stage.
- Stage progress.
- Batch status.
- Machine name.
- Operator name.
- Shift.
- Start and end timestamps.
- Production completion controls.
- Batch closure and reopening services.

Example manufacturing routing for buttons:

`Mixing → Casting → Turning → Polishing`

Generic production routing is also supported.

## 6.4 Batch Module Freeze

**Status: FROZEN**

The accepted batch scope includes:

- Batch creation.
- Automatic routing generation.
- Button-specific routing.
- Generic production routing.
- Start/complete stage actions.
- Current stage and stage progress.
- Batch status.
- Inspection permitted only after production completion.
- Workflow updater hook.
- Editable automatic timestamps.
- Batch execution frontend cards and timeline.

Do not redesign this module during P1-B2.

## 6.5 Remaining Production Work

Done in P3 (13 Dec 2026, see §17): recipe → job card materials (copied exactly, scaled by hand, D10), material issue from store and return (stock deducted at issue), raw-material stock and shortage alerts.

Still open:

- Production planning and capacity, machine/work-centre planning (deferred until machine data exists, D13).
- Production cost and wastage accounting.
- Material reservation ahead of issue (today stock is committed only when issued; shortage alerts serve job cards oldest first).

---

# 7. INSPECTION AND QUALITY CONTROL

**Status: IMPLEMENTED AND FROZEN FOR CURRENT WORKFLOWS**

## 7.1 Existing Responsibilities

- Inspection associated with ProductionBatch.
- Accepted quantity.
- Rejected quantity.
- Inspection records.
- Packet generation after accepted inspection.
- Rejection resolution.
- Rework inspection compatibility.

## 7.2 Accepted Rules

- Inspection is not the same as production completion.
- Inspection occurs after the relevant production work is complete.
- Accepted quantity becomes eligible for packing/stock processing.
- Rejected quantity is routed to scrap.
- Rejected quantity cannot be included in ordinary finished stock.
- Standard inspection and rework inspection have different quantity validation rules.

## 7.3 Rejection Handling

Phase 3B established:

- New rejection resolution is SCRAP-only.
- Historical `MOVE_TO_STOCK` records remain preserved.
- Scrap resolver is atomic.
- Quantity validation is required.
- ScrapLog records are retained.
- Optional weight information is supported.
- APIs support reading scrap logs and resolving rejection records.

Do not reintroduce `MOVE_TO_STOCK` as a new rejection option.

---

# 8. PACKING MODULE

**Status: IMPLEMENTED CORE WORKFLOW; PHASE 3E RESERVED-STOCK PACKING APPROVED**

## 8.1 Responsibilities

- Convert accepted production quantities into packets.
- Track packet quantity.
- Track physical packet status.
- Support packet availability.
- Support packing for a Sales Order.
- Support stock allocation and reserved-stock packing.

## 8.2 Frontend Routes

Existing routes include:

- `/packing`
- `/packing/packets`
- `/packing/packets/create?batch={batchId}`
- `/packing/packets/{packetId}`

## 8.3 Packet Status

Relevant physical statuses include:

- `AVAILABLE`
- `IN_STOCK`
- `DISPATCHED`

Packet physical status must not be confused with allocation status.

## 8.4 Reserved Stock Packing

Phase 3E Step 4 established:

- Stock packets can be allocated to an order.
- A reserved stock packet can be physically packed for that order.
- Partial packing can split a packet.
- Allocation type changes from `STOCK` to `ORDER` when physically packed.
- `STOCK_OUT` movement is recorded.
- Packing does not automatically dispatch goods.
- Packing does not create invoices.
- Packing does not mark the Sales Order fulfilled.

---

# 9. FINISHED STOCK MODULE

**Status: IMPLEMENTED; CORE STOCK ALLOCATION AND REWORK EXTENSIONS APPROVED**

## 9.1 Responsibilities

- Maintain accepted finished goods available for future orders.
- Track packets and quantities.
- Reserve stock against a destination Sales Order Line.
- Preserve manufacturing provenance.
- Support stock movement records.
- Support stock rework.

## 9.2 Allocation Rules

For direct stock allocation:

- Packet physical status remains `AVAILABLE`.
- `allocation_type = STOCK`.
- `reservation_status = RESERVED`.
- Destination Sales Order Line is recorded.
- FinishedStockPacket status becomes `RESERVED`.
- `ALLOCATED_TO_ORDER` movement is recorded.
- Allocation is not physical packing or dispatch.

## 9.3 Provenance

The following origin references are immutable:

- `originating_sales_order_line`
- `originating_job_card`
- `originating_batch`

Destination Sales Order Line is stored separately.

Partial splits must conserve quantity and retain parent-child provenance.

---

# 10. REWORK MODULE

**Status: PHASE 3E STEP 5 APPROVED AND FROZEN**

## 10.1 Purpose

Rework permits eligible finished stock to undergo additional internal processing without losing its original manufacturing history.

## 10.2 Accepted Workflow

1. Identify source finished-stock packet.
2. Initiate rework.
3. Split the source packet if partial rework is required.
4. Retain the unprocessed remainder as available/unreserved stock.
5. Record process loss.
6. Record process loss through ScrapLog.
7. Perform rework QC after process-loss recording.
8. Route QC rejection through the Phase 3B SCRAP-only resolver.
9. Generate new accepted packets from QC-approved output.
10. Preserve original manufacturing provenance and add rework lineage.
11. Consume source stock only after all quantities reconcile successfully.

## 10.3 Quantity Reconciliation

The invariant is:

`Input Quantity = Process Loss + QC Rejected Quantity + QC Accepted Quantity`

All quantities must reconcile before source stock is consumed.

## 10.4 Critical Restrictions

- Rework is internal.
- Never mark a Packet as `DISPATCHED` merely because it entered or completed rework.
- Source stock must not be consumed prematurely.
- Cancellation is permitted only before shop-floor execution and before loss/output/QC activity.
- Never restore the full source quantity after process loss has occurred.
- Rework ProductionRequest uses `sales_order_line = None` to avoid contaminating normal shortage and order-level accepted/rejected aggregation.
- Destination Sales Order Line belongs on `StockReworkOperation`.

## 10.5 Verification

Phase 3E Step 5 and the combined Phase 3E work were reported as passing 45 and 97 tests respectively.

---

# 11. DISPATCH MODULE

**Status: BACKEND AND FRONTEND STAGE 1 APPROVED AND FROZEN**

## 11.1 Responsibilities

- Select physically packed and available quantities.
- Prepare dispatch.
- Confirm dispatch.
- Record delivery confirmation.
- Support multiple dispatches.
- Support partial dispatches.
- Expose invoice eligibility after dispatch.

## 11.2 Lifecycle

`PREPARED → DISPATCHED → DELIVERED`

Meaning:

- `PREPARED`: Dispatch prepared, goods not yet confirmed as having left the factory.
- `DISPATCHED`: Goods have left the factory; invoice eligible.
- `DELIVERED`: Customer receipt confirmed; invoice eligibility remains valid.

## 11.3 Frontend Implementation

Reported completed:

- Status badge.
- Dispatch client and server integration.
- Dispatch detail view.
- Dispatch pages and forms.
- Dispatch item rows.
- PREPARED → DISPATCHED action.
- Invoice generation eligibility.
- DISPATCHED → DELIVERED action.
- Invoice card and generation modal.
- Invoice matching by strict prefix `INV-${dispatch.dispatch_number}-`, because the backend serializer does not expose `dispatch_id`.

## 11.4 Important Restrictions

- Do not invoice PREPARED dispatches.
- Do not mark delivered merely because an invoice exists.
- Do not mark an entire Sales Order fulfilled after a partial dispatch.
- Do not create artificial hold dispatches.
- Dispatch only physically packed and available quantities.

---

# 12. INVOICING — TALLY INVOICE DRAFTS

**Status: P1-T1 Tally invoice drafts, P1-T2 register and P3 credit days / paid-unpaid implemented and merged to `main`; awaiting owner review. P1-B1 payment records frozen and unused.**

## 12.1 Models (`backend/invoicing/models.py`)

### SalesInvoice (an ERP invoice draft)
- `invoice_number` — ERP draft reference, generated `INV-{dispatch_number}-{nn}`.
- `customer`, `dispatch`, `sales_order`, `invoice_date`, `due_date`, `remarks`, `created_at`.
- `taxable_amount`, `tax_amount`, `total_amount` (= taxable + tax).
- `draft_status` — `DRAFT` | `POSTED_TO_TALLY`.
- `tally_invoice_number`, `tally_invoice_date`, `posted_to_tally_at`, `posted_to_tally_by`, `created_by`.
- `status` — payment status (`UNPAID`/`PARTIAL`/`PAID`). Since P3 a manager marks a Tally invoice paid/unpaid (`paid_on`, `payment_marked_by/at`, `payment_remarks`); `PARTIAL` only arises from legacy P1-B1 payment records.
- `credit_days` (snapshot of the customer's credit days when entered in Tally) and `due_date` = Tally invoice date + credit days.
- `pdf_path` — unused (PDF is produced by Tally).

### SalesInvoiceItem
- `dispatch_item`, `sales_order_line`, `product`, `quantity`, `rate`, `amount` (taxable = qty × rate).
- `hsn_code` (snapshot from product), `gst_percentage`, `cgst_amount`, `sgst_amount`, `igst_amount`.
- `is_approved_excess` — true when the item bills units beyond the original order quantity at the excess rate.

### Payment
Unchanged from P1-B1. Not used by the UI (D11: payments are accounted in Tally).

## 12.2 Services and API

- `invoicing/services.py` — `generate_invoice_draft_for_dispatch`, `adjust_invoice_draft_quantities`, `mark_invoice_posted_to_tally`, `delete_invoice_draft`. All transactional, all write activity log entries.
- `POST /api/dispatch/{id}/generate-invoice/` — creates a draft for all uninvoiced dispatched quantity (unchanged URL; now delegates to the invoicing service).
- `GET /api/invoices/` — filters: `dispatch`, `sales_order`, `customer`, `draft_status`.
- `GET /api/invoices/{id}/`, `DELETE /api/invoices/{id}/` (DRAFT only).
- `POST /api/invoices/{id}/adjust-quantities/` — `{items: [{dispatch_item, quantity}]}`.
- `POST /api/invoices/{id}/mark-posted/` — `{tally_invoice_number, tally_invoice_date}`; also used to correct the Tally reference.
- Generic invoice create/update (`POST/PUT/PATCH /api/invoices/`) is disabled: drafts only come from dispatches.
- `POST /api/invoices/{id}/mark-payment/` — `{paid, paid_on, remarks}` (Tally invoices only); `GET /api/invoices/summary/`; list filters `payment_status`, `overdue` (P3).
- Payment endpoints (`/api/payments/`) are unchanged and unused.

## 12.3 Frontend

- `frontend/lib/api/invoicing-client.ts` / `invoicing-server.ts` — contracts match the serializer exactly.
- `components/dispatch/invoice-drafts-card.tsx` — dispatch detail shows all drafts for the dispatch (items, HSN, rate, taxable, GST split, totals, approved-excess flag) with "Adjust Quantities", "Mark Entered in Tally", "Correct Tally Reference" and "Delete Draft". "Generate Invoice Draft" / "Draft Remaining Units" appears while the dispatch has unbilled units.
- `dispatch-client.ts` no longer duplicates invoice types; `getDispatchById` added for client reloads.
- Verified in the browser on 12 Dec 2026 (generate, adjust, mark in Tally, second draft for the remainder, delivery).
- Invoice register `/invoices` (P1-T2, see §17 P3).

## 12.4 P1-B1 History (frozen)

P1-B1 added `amount_paid`/`balance_due`, payment validation (positive, no overpayment, customer match, no future date), transactional `select_for_update` payment create/update, payment status sync, and audited manager-only payment deletion. 16 invoicing tests. Kept intact; unused while Tally owns payments.

---

# 13. FINALISED DEVELOPMENT PHASES

## Phase 3A — Sales, Dispatch and Stock Foundations

**Status: APPROVED AND FROZEN**

Implemented and approved:
- Sales fulfilment target and approval metadata.
- Dispatch lifecycle foundations.
- Packet reservation/provenance foundations.
- Stock rework model foundations.
- Movement types and supporting services.
- Historical data backfill.

## Phase 3B — Rejection and Scrap Integrity

**Status: APPROVED AND FROZEN**

Implemented and approved:
- SCRAP-only new rejection resolution.
- Historical MOVE_TO_STOCK preservation.
- Atomic scrap resolver.
- Scrap logs.
- Quantity validation.
- Scrap APIs.

## Phase 3C — Surplus, Shortage and Dispatch Reconciliation

**Status: APPROVED AND FROZEN**

Implemented and approved:
- Cumulative Sales Order Line reconciliation.
- Surplus Option A and Option B.
- Order packet quantity caps and status gating.
- Shortage waiver metadata and service.
- PREPARED/DISPATCHED/DELIVERED lifecycle.
- Actual dispatched quantity tracking.

## Phase 3D — Shortage Recovery and Production Closure

**Status: APPROVED AND FROZEN**

Implemented and approved:
- Immutable original SalesOrderLine quantity.
- Effective fulfilment target.
- Commercial shortage calculation.
- Outstanding unproduced quantity.
- Active production calculations.
- Production closure metadata.
- Batch freeze/reopen services.
- Shortage recovery Job Card service.
- Duplicate recovery prevention.
- Batch and inspection guards.

## Phase 3E — Stock Allocation, Packing and Rework

**Status: STEPS 1–5 APPROVED AND FROZEN**

### Step 1: Schema Foundation
- Destination Sales Order Line on StockReworkOperation.
- FinishedStockMovement types.
- Nullable Packet and created_by support.

### Step 2: Inspection Compatibility
- Standard production uses planned quantity.
- Rework uses actual quantity.
- Validation compatibility established.

### Step 3: Direct Stock Allocation
- Full and partial allocation.
- Reservation state.
- Movement logging.
- Provenance preservation.

### Step 4: Reserved Stock Packing
- Partial packet split.
- STOCK → ORDER transition.
- STOCK_OUT movement.
- No dispatch or invoice side effects.

### Step 5: Finished Stock Rework
- Partial source packet splitting.
- Process loss.
- Scrap logging.
- QC.
- Accepted output packet generation.
- Provenance preservation.
- Atomic source consumption.

Combined Phase 3E tests were reported as passing.

---

# 14. REPOSITORY STABILISATION — P0 AND P0.1

**Status: APPROVED AND FROZEN**

## P0

- Added `backend/inventory/__init__.py` to resolve namespace package test discovery.
- Fixed frontend sales status import referencing obsolete `@prisma/client`.
- Fixed implicit `any` typing in purchase-order form.
- Django system check passed.
- Core tests passed.
- TypeScript errors resolved.

Inventory test coverage remains a documented gap: the inventory app reported zero tests. Do not fabricate tests merely to make a test count look healthy.

## P0.1

- Wrapped `/products/create` form in React Suspense to resolve Next.js prerender failure.
- Split backend Sales Order statuses from extended UI billing statuses.
- Preserved strict backend transitions and extended UI transitions.
- Confirmed the relevant `useSearchParams` usage.
- TypeScript zero errors.
- Next.js production build passed.
- 36 routes prerendered successfully.
- Django check passed.
- All migrations applied.
- 121 core tests passed at that checkpoint.

Do not undo these stabilisation changes.

---

# 15. CURRENT FRONTEND STATUS

## 15.1 Existing Technology

- Next.js App Router.
- React.
- TypeScript.
- Tailwind CSS.
- Radix UI.
- Lucide.
- Framer Motion.

## 15.2 Existing Operational Areas

The frontend includes or has substantial integration for:

- Product Master.
- Sales.
- Production.
- Batch execution.
- Inspection.
- Packing.
- Dispatch.
- Finished Stock.
- Surplus decisions.
- Shortage resolution.
- Stock allocation.
- Reserved-stock packing.
- Rework.

## 15.3 Known Technical Notes

- `proxy.ts` is the Next.js 16 convention; do not rename it based on older middleware assumptions.
- Axios and React Query exist in the project, but existing usage should be inspected before introducing new conventions.
- React Hook Form is installed; current forms may use controlled state.
- ~~"Produced" metric semantics~~ and ~~obsolete `MOVE_TO_STOCK` typing~~ — resolved 13 Dec 2026 (§21 items 4, 5, 17).
- API response types are generated from the serializers (`generated-types.ts`, §21 item 19); ESLint and `tsc` are at 0 problems — keep them there.
- Future changes must be verified with a fresh production build.

---

# 16. CURRENT DEVELOPMENT STOPPING POINT

## Exact Status (13 Dec 2026)

- Everything below is merged to `main` and pushed to GitHub; nothing is on an unmerged branch.
- **Implemented, awaiting owner review**: P1-T1 Tally invoice drafts, P1-T2 invoice register, P2-A roles, P2-B activity log, P2-C dashboard, P3 (company master, stock engine, GRN-to-stock, alerts, job card materials, credit days and payment reminders), P4 (setup checklist, owner + admin approval of company profile changes, user management), sign-in limit, frontend type/lint clean-up, rewritten `docs/`.
- The old P1-B2 plan (invoice registry/detail, payment recording/history UI, invoice PDF) is **superseded** by §0.1 decisions D1–D3, D7 and D11.

## Next

- Owner review of the stages above, then freeze them.
- Owner data entry before real use, prompted by the dashboard setup checklist: company profile (owner + admin approve), raw material minimum stock / MOQ, customer credit days, password reset (on `/users`) for accounts that relied on the removed shared passwords.
- Local production-level testing with real data (D13), then the deployment checklist in `docs/architecture-overview.md` §5.
- On hold by the owner: purchase order review (§18.1). Needs design: customer PO (§18.4), production planning (§18.3).

---

# 17. REMAINING IMPLEMENTATION ROADMAP (REPLANNED 12 DEC 2026)

Each stage: inspect code first, implement, run backend tests + `tsc` + production build, report, wait for approval, then freeze.

### P1-T1 — Tally Invoice Drafts
**Status: IMPLEMENTED; AWAITING REVIEW**
Draft generation from dispatch with order rate, excess rate and GST; quantity adjustment within dispatched quantity; DRAFT → POSTED_TO_TALLY with Tally reference; activity logging; corrected frontend client; dispatch detail integration.

### P1-T2 — Invoice Draft Register
**Status: IMPLEMENTED 13 Dec 2026 as part of P3 (see below)**
`/invoices` page: drafts pending Tally entry first, filters (customer, sales order, dispatch, draft status), totals from backend values only, link to dispatch, "Mark entered in Tally" from the list. Sidebar entry. Visibility follows P2-A.

### P2-A — Role Hierarchy and Access Control
**Status: IMPLEMENTED 12 Dec 2026 (owner-approved matrix); awaiting final review**

Roles (`users.User.role`, highest first): **admin > board > manager > staff**. Migration `users.0002_role_hierarchy_board_staff` renamed `owner`→`board`, `employee`→`staff` and set every superuser to `admin`. Default role is `staff`. A higher role always includes everything below it.

| Area | Admin | Board | Manager | Staff |
|---|---|---|---|---|
| Users and roles (`/users`; Django admin access follows the role) | ✓ | – | – | – |
| Customers, products, recipes, vendors, raw materials, warehouses | edit | edit | edit | view |
| Company profile (owner + admin: one proposes, the other approves, D14) | ✓ | ✓ | view | view |
| Sales orders (create/edit/confirm/hold/resume/cancel, prices) | ✓ | ✓ | ✓ | view, **no prices** |
| Customer decisions (resolve-surplus, resolve-shortage, production closure/reopen) | ✓ | ✓ | ✓ | – |
| Production requests and job cards | ✓ | ✓ | ✓ | view |
| Batches/stages, inspection, scrap resolution, packet generation, packing | ✓ | ✓ | ✓ | ✓ |
| Stock allocation to an order; starting/cancelling rework | ✓ | ✓ | ✓ | – (rework loss/QC steps: ✓) |
| Dispatch: prepare, confirm, delivery | ✓ | ✓ | ✓ | ✓ |
| Tally invoice drafts (incl. `POST /dispatch/{id}/generate-invoice/`) | ✓ | ✓ | ✓ | – |
| Purchase orders: create/edit/approve/cancel | ✓ | ✓ | ✓ | view, no prices |
| GRN: record/edit drafts | ✓ | ✓ | ✓ | ✓ (cost taken from the PO) |
| GRN approve/cancel; editing a non-draft GRN | ✓ | ✓ | ✓ | – |
| Development samples: create/edit | ✓ | ✓ | ✓ | ✓; approve/reject manager+ |
| Statistics, analytics, dashboard, reporting | ✓ | ✓ | – | – |

Implementation:
- `core/permissions.py` — `ROLE_RANK`, `has_role`, `can_see_prices`, and `RoleAccess`, configured per view with `read_role`, `write_role` and `action_roles`. Every viewset uses it; legacy names (`IsEmployee`, `ManagerOrAbove`, `FinancialAccess`…) map onto the hierarchy. The dashboard is now `board`+ (was `AllowAny`).
- `core/renderers.py` — `RoleAwareJSONRenderer` (global default) strips money fields (`unit_price`, `line_total`, `total_amount`, `rate`, `amount`, `unit_cost`, GST amounts…) from every response for staff, recursively. Exact key match; quantities and GST % untouched.
- `grn/serializers.py` — for staff, `unit_cost` always comes from the matching PO line and `status` is ignored (approval only via the manager action); staff cannot edit a non-draft GRN.
- Frontend: `lib/auth/roles.ts` (mirrors the ranks), `requireRole()` in `lib/auth/require-auth.ts`, manager-only `layout.tsx` gates on every create/edit route of manager-owned modules (redirect to `/?denied=manager` with a notice), role-aware sidebar ("Dashboard" for board/admin, "Home" workspace for others), and staff views without prices or manager actions (sales list/detail, dispatch detail, PO list/detail, GRN detail/form). `lib/format-money.ts` shows "—" for hidden amounts. The dashboard fetch now sends the session cookie.
- Tests: `core/tests_roles.py` (12 tests: hierarchy, dashboard, no price leaks for staff, order decisions, masters, production planning, PO/GRN approval, invoice drafts, GRN cost-from-PO).
- Follow-ups done: user management screen `/users` (13 Dec 2026, D14) — Django admin access now follows the role for users edited there; activity-log viewer (P2-B); `reporting` views removed (P2-C).

### P2-B — Activity Log Coverage
**Status: IMPLEMENTED 13 Dec 2026; awaiting review** (details in §18.5)
One entry per successful API write via `activity_log.middleware.ActivityLogMiddleware`; sign-in/out (incl. failed attempts) logged; board/admin API `/api/activity-logs/` and viewer page `/activity`.

### P3 — Stock, Materials and Payment Reminders (13 Dec 2026)
**Status: IMPLEMENTED; awaiting owner review.** Decisions D8–D13.

- **Company master** — `backend/company/` singleton `CompanyProfile` (legal/trade name, GSTIN, PAN, state, state code, addresses, contact, `payment_reminder_days`). `GET /api/company-profile/` (staff+), `PUT/PATCH` admin. Frontend `/settings/company`. Prefills PO billing/shipping.
- **Raw materials** — `minimum_quantity` (minimum stock) and `reorder_quantity` (MOQ) required; `kg_per_litre` optional. `raw_materials/units.py` converts units (4 dp, `STOCK_PLACES`). Recipes must use a unit convertible to the material's base unit.
- **Stock engine** — `inventory/stock.py move_stock()` is the only writer of raw material stock: atomic, row-locked, refuses outward beyond available, writes the immutable `StockLedger`, then re-evaluates alerts. Invariant checked by `manage.py check_stock_integrity` (stock row == ledger IN − OUT). Manual adjustments: `POST /api/stock-ledger/adjust/` (manager, remarks required).
- **GRN** — statuses DRAFT / APPROVED / CANCELLED. `grn/services.py approve_grn` (DRAFT only, PO approved/partially received, within pending PO qty after unit conversion, updates PO lines and status, PURCHASE_IN stock) and `cancel_grn` (APPROVED → GRN_REVERSAL only if stock unused).
- **Alerts** — `backend/alerts/`: one OPEN alert per condition key with an event history. Kinds: LOW_STOCK (message includes open job card demand and a suggested order ≥ MOQ), MATERIAL_SHORTAGE (per job card material line; oldest job card served first), PAYMENT_DUE, PAYMENT_OVERDUE (managers+ only). `GET /api/alerts/`, `/api/alerts/summary/`; notification bell in the top bar, `/alerts` page. `manage.py refresh_alerts` re-checks everything; payment alerts are also refreshed when alerts are read (at most every 10 minutes per process).
- **Job card materials** — `production/materials.py`; API on `/api/production/{id}/`: `materials/`, `scale-materials/` (`{anchor, mode: quantity|percent, value, preview}`), `issue-suggestion/`, `issue-materials/`, `return-materials/` (staff+). Issue = PRODUCTION_CONSUMPTION, return = PRODUCTION_RETURN to the lot issued from; `issued_quantity` in the stock unit. Scaling below issued quantity is refused. Completed/cancelled job cards are closed (their shortage alerts close). Frontend: "Raw materials" card on the job card page.
- **Credit and payments** — `Customer.credit_days` (backfilled from the credit terms text; empty = no due date). On "entered in Tally" the invoice snapshots `credit_days` and `due_date = tally_invoice_date + credit_days`. `POST /api/invoices/{id}/mark-payment/` (`{paid, paid_on, remarks}`, Tally invoices only). `GET /api/invoices/summary/` and filters `payment_status`, `overdue`.
- **P1-T2 Invoice register** — `/invoices` (manager+, sidebar "Invoices"): drafts to enter in Tally first, views All / To enter in Tally / Unpaid / Overdue / Paid, customer filter, totals from the backend, row actions (mark entered in Tally, mark paid/unpaid).
- Tests: `company/tests.py` (6), `raw_materials/tests.py` (7), `inventory/tests.py` (16), `production/tests_materials.py` (11), `invoicing/tests_payment_reminders.py` (6), `sales/tests.py` (1).
- Not done: purchase order live status in alerts (planned with the PO review), production planning (D13), dashboard analytics (P2-C).

### P2-C — Analytics and Management Dashboards (board/admin only)
**Status: IMPLEMENTED 13 Dec 2026; awaiting review**
- `dashboard/analytics.py` (definitions documented at the top of the file): `GET /api/dashboard/analytics/?range=30d|90d|12m|fy` (board+). Period figures with previous-period comparison (orders booked before GST, dispatched units, invoiced value before GST, accepted/rejected and rejection rate) and day/week/month series; snapshot (open backlog by effective target valued at order/excess rate, late lines, finished stock, receivables, job cards, alerts); top customers and products; finished stock by product. Financial year start month comes from `CompanyProfile.financial_year_start_month` (default 4).
- `GET /api/dashboard/overview/` now returns the real snapshot + latest activity (mock efficiency removed).
- Frontend `/` for board/admin: period presets, stat tiles with deltas, three charts (validated dark palette, hover tooltips, table views), backlog/customer/product/stock tables, recent activity. Old mock widgets removed.
- The unrouted `reporting` views (referencing models that no longer exist) were removed.
- Tests: `dashboard/tests.py` (5).

### P4 — Setup checklist, owner + admin approval, user management (13 Dec 2026)
**Status: IMPLEMENTED; awaiting owner review.** Decision D14.
- **Setup checklist** — `GET /api/setup-status/` (board+; `company/services.py setup_status`): owner and admin logins exist, company profile required fields, raw materials with minimum stock 0, active customers without credit days, pending company change. Shown at the top of the dashboard until complete.
- **Company profile approval** — `company.CompanyProfileChange` (PENDING → APPROVED / REJECTED / CANCELLED, at most one pending). `POST /api/company-profile/changes/` (board or admin proposes changed fields + reason), `.../{id}/approve/` and `/reject/` (only the other role, never the proposer; a second admin cannot stand in for the owner), `/cancel/` (proposer). Approval re-validates and applies; an APPROVAL_PENDING alert (board+ only) stays open until decided. Direct `PUT/PATCH /api/company-profile/` is gone. Frontend `/settings/company`: pending diff with approve/reject/withdraw, propose form, history.
- **Credit days** required when creating a customer (API and form).
- **User management** — `users/views.py` `UserViewSet` (admin only): list, create (initial password, Django validators), edit full name / role / active, `set-password` (signs the user out everywhere), `unlock` (clears the failed sign-in lock). Users are deactivated, never deleted; an admin cannot change their own role or deactivate themselves; at least one active admin remains. `is_staff`/`is_superuser` follow the role (admin only). New `User.full_name`. Sign-in now records `last_login`. Frontend `/users` (sidebar "Users", admin only).
- Tests: `company/tests.py` (9), `users/tests.py` (4), `customers/tests.py` (1), last sign-in in `authentication/tests.py`.

### Deferred / needs owner review before any work
- Full payment records in ERP (D11 keeps them in Tally; manual paid/unpaid only). P1-B1 payment backend unused.
- Invoice PDF (D7) — Tally.
- Purchase order review (§18.1): live PO status on shortage alerts, purchase requisitions.
- Customer PO workflow (§18.4).
- Production planning (§18.3).
- PostgreSQL/AWS deployment, secret management, backups.

---

# 18. FUTURE BUSINESS AND OPERATIONAL MODULES

These areas were part of the broader ERP vision, but their current implementation status and exact design require a fresh repository audit before work begins.

## 18.1 Purchase and Raw Material Management
**Status: PARTLY IMPLEMENTED (13 Dec 2026); review ON HOLD by the owner**

Implemented: raw material master (minimum stock, MOQ, unit factor), vendors and material sources (SM codes), purchase orders with approval, goods receipts that add stock on manager approval (P3), stores and the immutable stock ledger, material issue to job cards and returns, low-stock alerts. Not implemented: purchase requisitions, raw material inspection on receipt, supplier invoices and payments, live PO status on shortage alerts.

Potential scope:
- Raw material master.
- Supplier association.
- Purchase requisitions.
- Purchase orders.
- Goods receipt.
- Raw material inspection.
- Raw material stock.
- Supplier invoices and payment tracking.
- Material issue to production.
- Material returns.
- Purchase history.

Important dependency:
- Recipe/BOM integration must be established before raw-material consumption can be considered complete.

Do not assume the existing inventory app already supports these workflows.

## 18.2 Recipe and BOM Integration
**Status: IMPLEMENTED FOR CURRENT NEEDS (P3, 13 Dec 2026)**

Answers, from the code and decision D10:
- Recipe versions: not versioned. One recipe per development sample; it is locked once the sample is approved. Each job card keeps its own copy (`JobCardMaterial.recipe_quantity`).
- Approval: through the development sample's approval (manager+), which freezes the recipe.
- Quantities: copied exactly from the recipe, not derived from planned quantity; staff scale them on the job card (one material by quantity or %, the rest in proportion).
- Actual issues: recorded per job card material and per store lot (ledger `reference_type = JOB_CARD`); returns go back to the lot issued from.
- Actual vs standard: required (scaled) vs issued per material is shown on the job card; no variance report yet.
- Stock is deducted at issue, not at production completion.
- Not implemented: wastage/process-loss accounting for raw materials, material substitution.

## 18.3 Production Planning and Availability
**Status: PLANNED; NEEDS DESIGN REVIEW**

Potential functionality:
- Production demand planning.
- Capacity planning.
- Machine/work-centre scheduling.
- Raw material availability.
- Finished-stock availability.
- Order priority.
- Production queue.
- Expected completion dates.
- Production delays and bottlenecks.

Earlier architectural discussions included a Planning/Availability Bridge. It should be treated as a future integration layer rather than an already accepted implementation.

## 18.4 Customer Purchase Order Management
**Status: PLANNED; NEEDS DESIGN REVIEW**

Potential scope:
- Customer PO reference.
- Customer PO document.
- PO line items.
- PO-to-Sales-Order relationship.
- Multiple products per customer PO.
- PO quantity and rate validation.
- Customer PO revision history.
- PO acknowledgement.

Earlier planning distinguished Customer PO, Sales Order and Sales Order Lines. The exact relationship and workflow must be finalised before implementation.

## 18.5 Activity Log and Audit
**Status: IMPLEMENTED (P2-B, 13 Dec 2026); awaiting review**

Model: `activity_log.ActivityLog` (user, action, module, reference_id, description, ip_address, timestamp). Helper: `activity_log.utils.log_activity(...)`. No schema change in P2-B.

How it is written (one entry per operation, no duplicates):
- `activity_log/middleware.py` — `ActivityLogMiddleware` (last in `MIDDLEWARE`) logs every **successful (2xx) POST/PUT/PATCH/DELETE under `/api/`**: user, client IP, module, `reference_id` = record pk, and a readable description with the record's own reference (order/dispatch/job card/batch/packet… number), the before → after values of changed fields for detail routes, and the submitted values for creates (password/token fields never copied). Failed (4xx/5xx) and denied requests and all reads are not logged. A failure while logging is written to the server log and never breaks the operation.
- `activity_log/registry.py` — module names, action mapping (e.g. `confirm`→APPROVE, `mark_dispatched`→STATUS_CHANGE "dispatch confirmed", `resolve_surplus`→UPDATE) and the skip lists. Unlisted viewsets are still logged under a name derived from their class.
- Skipped by the middleware because they log themselves: invoice drafts and `POST /dispatch/{id}/generate-invoice/` (`invoicing/services.py`, module `SalesInvoice`), payments (`invoicing/views.py`), sign-in/out (`authentication/views.py`, module `Auth`, incl. failed sign-in attempts with no user).
- Covered therefore: sales orders (all actions incl. surplus/shortage decisions), customers, products, recipes, samples, vendors, raw materials, material sources, warehouses, stock ledger, POs, GRNs, production requests, job cards, batches and stage start/complete, inspection and rejection resolution, packets/generation/pack-reserved/send-to-rework, finished-stock allocation, rework (create/loss/QC/cancel), dispatch create/confirm/deliver.
- Not covered: writes done outside the API (Django admin, management commands, shell scripts). Production closure/reopen has no API endpoint yet.
- `POST /api/sales-orders/` now returns `id` and `order_number` (read-only) so the new order can be referenced.

Reading it (board and admin only, D5):
- `GET /api/activity-logs/` — read-only, newest first, 50 per page (`page`, `page_size` ≤ 200). Filters: `module`, `action`, `user` (id or email fragment), `reference_id`, `q` (description text or reference), `date_from` / `date_to` (YYYY-MM-DD in server time, or an ISO timestamp with offset). `GET /api/activity-logs/facets/` gives modules, actions and users for filter menus.
- Frontend `/activity` (`app/activity/page.tsx`, `requireRole("board")`), sidebar "Activity Log" under Overview, hidden for manager/staff. Filters use the viewer's own time zone; timestamps shown in local time; module references link to the record's page.
- Tests: `activity_log/tests.py` (11).

## 18.6 Workforce and Machine Tracking
**Status: LIMITED / FUTURE SCOPE**

Current production batch records include:
- Machine name.
- Operator name.
- Shift.
- Start/end times.

Advanced workforce tracking is not a priority. The ERP should remain operationally lean unless a clear manufacturing requirement justifies expansion.

## 18.7 Customer Communication and Payment Reminders
**Status: IMPLEMENTED (P3, 13 Dec 2026; re-opened by the owner, D11)**

Customer credit days, due dates (Tally invoice date + credit days), due-soon and overdue alerts for managers and above, manual paid/unpaid marking in the invoice register. Payment accounting stays in Tally; no reminders are sent to customers.

---

# 19. DASHBOARDS AND ANALYTICS

**Status: IMPLEMENTED AS P2-C (13 Dec 2026), see §17. The list below is the original wish list; items not yet on the dashboard (machine/operator workload, rework stock, scrap, movement history, surplus/shortage history) remain candidates.**

Access: **board and admin only** (§0.1 D5).

Code: `dashboard/analytics.py`, `dashboard/views.py`, frontend `app/page.tsx`.

Potential views:

### Management Overview
- Sales order status, pending production, production completion, quality rejection, finished stock, pending packing, dispatch status, invoice drafts pending Tally entry.

### Production Overview
- Active job cards, batch stage status, machine/operator workload, planned vs accepted quantities, production delays.

### Stock Overview
- Available, reserved, packed, rework stock; scrap; stock movement history.

### Sales and Quantity Analytics
- Ordered vs agreed vs dispatched quantities per customer/product/period; surplus and shortage history; dispatched value from invoice drafts.

All metrics must derive from existing transactional sources. Do not create a second source of truth for quantities or financial totals. Payment/outstanding analytics are out of scope while payments live in Tally.

---

# 20. FRONTEND DESIGN DIRECTION

**Status: GENERAL DESIGN DIRECTION ACCEPTED; INDIVIDUAL FUTURE PAGE DESIGNS NEED REVIEW**

The intended interface should be:

- Professional and enterprise-oriented.
- Clean and operationally efficient.
- Interactive.
- Consistent across modules.
- Responsive.
- Smooth, with restrained animation.
- Built around reusable components.
- Suitable for future expansion.

Technology direction:
- Next.js.
- Tailwind.
- Radix UI.
- Lucide.
- Framer Motion.

Future visual enhancements may include:
- 3D visual placeholders.
- AR/VR integration placeholders.
- More advanced operational visualisations.

These are design possibilities, not approved requirements for the immediate invoicing stage.

---

# 21. TECHNICAL DEBT AND KNOWN REVIEW ITEMS

The following must not be forgotten:

1. ~~Inventory app has no dedicated tests.~~ `inventory/tests.py` (16) since 13 Dec 2026.
2. SQLite does not provide PostgreSQL-style row-level locking. Production concurrency must be verified on the intended production database.
3. `proxy.ts` is the Next.js 16 convention; do not apply outdated middleware assumptions.
4. ~~Produced metric semantics~~ — relabelled, see item 17.
5. ~~Obsolete `MOVE_TO_STOCK` typing in the packet client~~ — removed 13 Dec 2026.
6. ~~Dashboard overview partly mocked~~ — rebuilt in P2-C.
7. ~~`reporting` views not routed~~ — removed in P2-C.
8. ~~Company state hardcoded to Karnataka~~ — company master (P3).
9. ~~Recipe → JobCardMaterial scaling~~ — manual proportional scaling on the job card (D10, P3).
10. Development `SECRET_KEY` committed in settings (§0.3 item 11).
11. ~~`SalesOrder.order_number` used `count() + 1` and a fixed year~~ — fixed 13 Dec 2026 (continues from the year's highest number).
12. Two `allocate_stock_packet_to_order_service` functions: the live one is `finished_stock/services.py` (API and all tests). `packing/services.py` holds only an unused delegating wrapper; left in place (Phase 3E frozen).
13. PostgreSQL concurrency testing remains deferred.
14. ~~GRN `APPROVED` status not in choices~~ — fixed 13 Dec 2026 (DRAFT/APPROVED/CANCELLED, COMPLETED migrated to APPROVED; approval atomic, via services).
15. ~~Sign-in rate limiting / insecure cookies~~ — 13 Dec 2026: `authentication/throttle.py` locks an account after `LOGIN_MAX_FAILURES_PER_EMAIL` (5) failures and an address after `LOGIN_MAX_FAILURES_PER_IP` (20) for `LOGIN_LOCKOUT_SECONDS` (900), keyed on the connection address (not X-Forwarded-For); HTTP 429. Counters use Django's cache: with several worker processes configure a shared cache (Redis). Auth cookies are `secure` whenever `DEBUG` is off (`AUTH_COOKIE_SECURE` env overrides). Earlier: ~~Sign-in backdoor~~ **Fixed 13 Dec 2026:** `LoginView` now accepts only the account's own password (email matched case-insensitively; inactive accounts refused), returns one generic "Invalid email or password." for every failure, no longer writes `login_debug.log`; `CookieJWTAuthentication` no longer prints tokens. Removed: shared passwords `admin`/`admin123`/`password` and the `admin` → `admin@…` prefix shortcut. Tests: `authentication/tests.py` (7). Accounts that only worked through the shared passwords need `python manage.py changepassword <email>`. Still open: no sign-in rate limiting; cookies are `secure=False` (set True behind HTTPS).
16. `SalesOrder` `resume` returns an order to `DRAFT` — intended (owner, 13 Dec 2026): re-approval is explicit.
17. The frontend "Produced" figures were relabelled (13 Dec 2026): job card → "Inspected" (accepted + rejected); sales line → "Planned on job cards" (sum of job card planned quantities). API field names unchanged.
18. ~~Dashboard overview fixed efficiency (98.2)~~ — removed in P2-C.
19. **Frontend typing (13 Dec 2026).** `python manage.py generate_api_types` writes `frontend/lib/api/generated-types.ts` from the DRF serializers (method fields: `METHOD_FIELD_TYPES` in the command); run it after any serializer change, `--check` in CI. Hand-written types for nested sections: `lib/api/production-types.ts`, `lib/api/inspection-types.ts`. Server fetchers go through `authenticatedFetch` (expired session → sign-in, not a 500); pages that catch errors call `unstable_rethrow`. Fixed along the way: inspection page never offered rejection resolution (no top-level id), sales order surplus/shortage cards lacked their fields (now in `SalesOrderOverviewLineSerializer`), shortage recovery job cards never listed, job card list batch allocation, warehouse remarks, vendor contact, PO material name, production request form hook order, sales list "due" colour for orders without a date.

---

# 22. TESTING AND RELEASE ACCEPTANCE POLICY

Every implementation stage must include:

## Backend
- Django system check.
- Migration consistency check.
- Relevant module tests.
- Core regression tests.
- Integration tests.
- Validation and permission tests.
- Transaction and rollback tests where applicable.

## Frontend
- TypeScript check.
- Lint/check commands.
- Production build.
- Route verification.
- API response compatibility.
- Loading, error and empty states.
- Permission-sensitive UI behaviour.

## Cross-module
- Verify that the new workflow does not break frozen modules.
- Verify that quantity and financial totals remain consistent.
- Verify that provenance remains intact.
- Verify that no duplicate event or movement is created.
- Verify that failed operations roll back correctly.

## Git
- Inspect Git status before implementation.
- Report exact files modified.
- Avoid destructive Git commands.
- Preserve unrelated user changes.
- Report the final working-tree status.

A stage is not frozen until its implementation report has been reviewed and approved.

---

# 23. MASTER IMPLEMENTATION ROADMAP

| Order | Workstream | Current status |
|---|---|---|
| 1 | Project foundation | Completed |
| 2 | Product Master | Completed |
| 3 | Customer Master foundation | Completed |
| 4 | Sales core | Implemented |
| 5 | Production and Job Cards | Implemented |
| 6 | Batch workflow | Frozen |
| 7 | Inspection and rejection | Frozen |
| 8 | Packing | Implemented |
| 9 | Finished Stock | Implemented |
| 10 | Dispatch backend/frontend | Approved and frozen |
| 11 | Phase 3A–3E | Approved and frozen |
| 12 | P0/P0.1 stabilisation | Approved and frozen |
| 13 | P1-B1 backend payment integrity | Frozen; unused (payments in Tally) |
| 14 | Code audit + git baseline (12 Dec 2026) | Done (`af258c9`) |
| 15 | P1-T1 Tally invoice drafts | Implemented; awaiting review |
| 16 | P1-T2 Invoice draft register | Implemented (13 Dec 2026, in P3); awaiting review |
| 17 | P2-A Role hierarchy / access control | Implemented (12 Dec 2026); awaiting review |
| 18 | P2-B Activity log coverage | Implemented (13 Dec 2026); awaiting review |
| 19 | P2-C Analytics and dashboards (board/admin) | Implemented (13 Dec 2026); awaiting review |
| 20 | P3 company master, stock engine, GRN-to-stock, alerts, job card materials, payment reminders | Implemented (13 Dec 2026); awaiting review |
| 21 | Purchase order review (live PO status on alerts, requisitions) | Needs design |
| 22 | Customer PO workflow | Needs design |
| 23 | Production planning/availability | Needs design |
| 24 | Full payment records in ERP | Deferred (D11: manual paid/unpaid only) |
| 25 | Invoice PDF | Out of scope (Tally) |
| 26 | PostgreSQL/AWS deployment, secrets, backups | Future |

---

# 24. EXACT HANDOVER INSTRUCTIONS — WHERE TO RESUME

## Current freeze boundary

Do not reopen without a demonstrated defect and owner approval:
- P0/P0.1.
- Phase 3A–3E.
- Batch module.
- Inspection/rejection workflow.
- Dispatch Stage 1 (P1-T1 only added read-only invoiced quantities to the dispatch item serializer, moved invoice generation into the invoicing service, and fixed the class-level import bug in `dispatch/views.py`).
- P1-B1 payment backend.

## Immediate next action

1. Owner reviews the stages listed in §16 (all on `main`) and approves them for freezing.
2. Owner enters the setup data listed in §16 "Next".
3. Local production-level testing with real data; fix what it finds.
4. Then, as the owner decides: purchase order review (on hold), customer PO, production planning, deployment.

## Rules for every stage

- Read the actual code first; §0 lists known traps.
- Backend rules stay on the backend; the frontend shows backend values.
- Run `python manage.py test` (expect all to pass), `python manage.py generate_api_types --check`, `python manage.py generate_docs --check`, `npx tsc --noEmit`, `npx eslint .` (expect 0 problems) and `npm run build` (full list: `docs/developer-onboarding.md` §5).
- After changing a model, serializer, view or URL, re-run `generate_api_types` and `generate_docs` and commit the output.
- Inspect `git status` before and after; never commit secrets, `node_modules`, `.next`, `venv` or databases.

---

# 25. FINAL PROJECT COMPLETION DEFINITION

The ERP should be considered operationally complete only when the following end-to-end scenarios work:

1. Create a customer and product.
2. Create a Sales Order with multiple lines.
3. Confirm the Sales Order.
4. Generate a Production Request.
5. Create a Job Card.
6. Generate and execute production batches.
7. Track all manufacturing stages.
8. Record actual inspection quantities.
9. Route rejected quantities to scrap.
10. Generate accepted production packets.
11. Pack accepted order quantities.
12. Reconcile cumulative production and order surplus/shortage.
13. Retain surplus as finished stock or obtain customer approval for excess.
14. Allocate existing finished stock to another Sales Order.
15. Pack reserved stock without prematurely dispatching it.
16. Initiate and complete internal rework.
17. Preserve all original manufacturing provenance.
18. Prepare and confirm partial or full dispatches.
19. Support multiple dispatches against one order.
20. Generate invoice drafts only from actual dispatched quantities, for manual entry into Tally.
21. Support multiple invoice drafts per dispatch/order where applicable.
22. Track invoice due dates and paid/unpaid (payment accounting stays in Tally, D11).
23. Record the Tally invoice reference against every draft.
24. Provide role-based access (admin/board/manager/staff) and full auditability.
25. (Invoice document/PDF produced by Tally.)
26. Provide board/admin analytics on sales, quantities and production.
27. Maintain consistent audit history.
28. Provide reliable operational reporting.
29. Pass regression and integration testing.
30. Complete production deployment, database migration, storage and backup setup.

# 26. FINAL STATUS SUMMARY

**Completed and frozen:**
- Core foundation, Product Master, core Sales/Production, Batch, Inspection and rejection, Packing, Finished Stock, Dispatch, Phase 3A–3E, P0/P0.1, P1-B1 (payments; unused).

**Implemented, awaiting review:**
- P1-T1 Tally invoice drafts; P2-A roles; P2-B activity log; P2-C dashboard; P3 stock, job card materials, alerts, credit days and payment reminders, invoice register (P1-T2); sign-in limit; frontend type/lint clean-up; rewritten `docs/`.

**Next:**
- Owner review and freeze → setup data → local production-level testing (D13) → purchase order review (on hold by owner).

**Needs review before any work:**
- Purchase order workflow review, Customer PO, production planning (needs machine data).

**Out of ERP scope while Tally owns them:**
- Invoice issuing and PDF, payment accounting (the ERP only tracks paid/unpaid and reminds, D11).

**Primary development rule:** Do not redesign or disturb completed workflows. Follow the code and §0; review each stage, freeze approved work, proceed sequentially.
