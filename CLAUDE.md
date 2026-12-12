# VERITAS TRIMS ERP (VRT)
## Consolidated Project Status, System Design, Business Rules and Remaining Implementation Roadmap

**Project:** Veritas Trims ERP  
**Repository:** `ERP-Veritas`  
**Backend:** Django + Django REST Framework  
**Frontend:** Next.js App Router, React, TypeScript, Tailwind CSS  
**Database:** SQLite for local development  
**Future deployment direction:** AWS-based deployment  
**Report date:** 12 December 2026  
**Purpose:** Complete development handover and implementation reference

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

The existing codebase is organised into Django applications, including:

- `core`
- `sales`
- `production`
- `inspection`
- `packing`
- `finished_stock`
- `dispatch`
- `invoicing`
- `activity_log`
- `inventory`

Inspection and Packing are part of the broader production/inspection/packing operational area. Do not create duplicate applications or models without first inspecting the current repository.

The frontend has operational routes including:

- `/sales`
- `/production`
- `/inspection`
- `/packing`
- `/packing/packets`
- `/dispatch`
- `/stock`

Other routes must be checked against the actual repository before being treated as implemented.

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

## 3.7 Invoice and Payment

- Invoice eligibility begins only when goods have actually been dispatched.
- `PREPARED` dispatches cannot be invoiced.
- `DISPATCHED` and `DELIVERED` dispatches are invoice-eligible.
- Invoices must reflect actual dispatched quantities.
- Multiple invoices and partial invoices are supported.
- Multiple payments per invoice are supported.
- Invoice status is separate from Sales Order status.
- Delivery confirmation is separate from invoice eligibility.
- Payment amount cannot exceed the remaining invoice balance.
- Payment amount must be positive.
- Customer on payment must match invoice customer.
- Payment status must update consistently.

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

Needs further review before implementation:

- Full Recipe/BOM-to-JobCardMaterial integration.
- Actual material reservation and consumption.
- Raw material stock deduction.
- Material shortage handling.
- Production planning and capacity.
- Machine/work-centre planning.
- Production cost and wastage accounting.

Earlier project planning identified Recipe integration and material consumption as incomplete areas. Their current status must be re-audited against the actual repository before implementation.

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

# 12. INVOICING AND PAYMENT MODULE

**Status: P1-B1 BACKEND APPROVED AND FROZEN; FRONTEND PENDING**

## 12.1 Backend Models

The invoicing application includes:

### SalesInvoice
Relevant fields include:

- Invoice number
- Customer
- Dispatch reference
- Sales Order reference
- Invoice date
- Due date
- Total amount
- PDF path
- Status
- Remarks
- Creation timestamp

Supported invoice statuses:

- `UNPAID`
- `PARTIAL`
- `PAID`

`CANCELLED` is not currently a supported persisted status.

### SalesInvoiceItem

- Invoice reference.
- Dispatch item reference, where applicable.
- Sales Order Line reference, where applicable.
- Product.
- Quantity.
- Rate.
- Amount.

### Payment

- Customer.
- Sales Invoice.
- Amount paid.
- Payment date.
- Payment mode.
- Remarks.
- Creation timestamp.

Supported payment modes include:

- CASH
- BANK
- UPI
- CHEQUE

## 12.2 P1-B1 Completed Backend Work

**Status: APPROVED AND FROZEN**

- Added `SalesInvoice.amount_paid` property.
- Added `SalesInvoice.balance_due` property.
- Decimal-based calculations.
- Zero-payment default of `Decimal("0.00")`.
- Payment status synchronisation.
- Positive amount validation.
- Zero and negative amount rejection.
- Overpayment prevention.
- Fully paid invoice rejection.
- Customer mismatch validation.
- Future payment date rejection.
- Controlled invalid invoice errors.
- Transactional payment creation/update.
- `select_for_update()` locking.
- Read-only serializer fields for amount paid and balance due.
- Manual invoice create/update model validation using `full_clean()`.
- DRF validation errors instead of unhandled server errors.
- Invoice eligibility protection for PREPARED dispatches.
- Invoice item dispatched-quantity validation.

## 12.3 Payment Deletion

Existing behaviour was inspected:

- Payment deletion was already supported.
- It is restricted to `ManagerOrAbove`.
- Deletion is performed transactionally.
- Invoice status is recalculated.
- Activity log records the deletion, user, IP address, payment ID and invoice reference.

Do not add a separate reversal system or change deletion semantics without a separately approved design.

## 12.4 P1-B1 Verification

Reported:

- 16 invoicing tests passed.
- 137 core backend tests passed in the original P1-B1 report.
- 10 integration tests passed in the original report.
- Django system check passed.
- No pending migrations.
- Final focused verification reran the 16 invoicing tests successfully.

The 137 core and 10 integration tests were not reported as rerun after the final focused verification gate.

## 12.5 Frontend Still Pending

Not yet implemented:

- Dedicated `invoicing-client.ts`.
- Invoice registry page.
- Invoice detail page.
- Payment history interface.
- Record payment form/modal.
- Payment list and detail presentation.
- Invoice and payment navigation.
- Invoice search/filtering.
- Outstanding balance views.
- PDF viewing/download workflow.

The dispatch detail already contains invoice-generation functionality. Preserve it.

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
- A historical audit identified a semantic discrepancy around a displayed Produced metric versus backend planned Job Card quantities. This remains a UI cleanup/review item.
- A packets-client TypeScript union was reported to include obsolete `MOVE_TO_STOCK`; check and clean only in an authorised frontend cleanup stage.
- The old P0 build blockers were resolved, but future changes must be verified with a fresh production build.

---

# 16. CURRENT DEVELOPMENT STOPPING POINT

## Exact Status

**P1-B1 is approved and frozen.**

The final review confirmed:
- CANCELLED is not a supported persisted invoice state.
- Payment deletion is pre-existing and audited.
- Manual invoice update validation is transactionally implemented.
- The 16 invoicing tests passed.
- No migration changes were required.

## Next Authorised Stage: P1-B2.1

**Name:** Frontend Invoicing API Client and Contract Integration.

A detailed implementation prompt has already been prepared and issued.

### P1-B2.1 Scope

1. Inspect actual backend invoice and payment serializers, views, URLs and models.
2. Inspect dispatch invoice-generation integration.
3. Inspect existing frontend API conventions.
4. Create a dedicated frontend invoicing API client.
5. Define accurate TypeScript interfaces for invoices, invoice items and payments.
6. Support actual backend invoice list/detail operations.
7. Support payment list/detail and recording.
8. Support manual invoice operations only if genuinely supported by the existing backend.
9. Preserve existing dispatch invoice-generation behaviour.
10. Handle backend validation errors clearly.
11. Run TypeScript, lint/check and production build.
12. Report exact files and API contracts used.

Suggested client path:

`frontend/lib/api/invoicing-client.ts`

### Explicitly Not Authorised Yet

- Invoice registry UI.
- Invoice detail UI.
- Payment management UI.
- PDF generation.
- Credit notes.
- Invoice cancellation.
- Accounting redesign.
- Tax redesign.
- Backend modifications.
- New endpoints or migrations.

**Stop after P1-B2.1 and submit the report for approval.**

This is the precise point from which development should resume.

---

# 17. REMAINING IMPLEMENTATION ROADMAP

The following roadmap separates authorised next work from planned work that still requires design or review.

## P1-B2 — Frontend Invoicing and Payments

### P1-B2.1 — API Client and Contract Integration
**Status: AUTHORISED; NOT YET EXECUTED**

Deliverable:
- Dedicated invoicing API client.
- Accurate TypeScript contracts.
- Dispatch invoice integration preserved.
- Error handling.
- Build and type verification.

### P1-B2.2 — Invoice Registry
**Status: PLANNED; NEEDS REVIEW BEFORE IMPLEMENTATION**

Expected functionality:
- Invoice listing.
- Invoice number.
- Customer.
- Related Sales Order and dispatch references.
- Invoice date.
- Due date.
- Total amount.
- Amount paid.
- Balance due.
- Payment status.
- Search and filters.
- Navigation to invoice detail.

The registry must use backend values and must not recalculate financial balances independently.

### P1-B2.3 — Invoice Detail
**Status: PLANNED; NEEDS REVIEW BEFORE IMPLEMENTATION**

Expected functionality:
- Invoice header.
- Customer information.
- Dispatch reference.
- Sales Order reference.
- Invoice line items.
- Product, quantity, rate and amount.
- Total amount.
- Amount paid.
- Balance due.
- Payment status.
- Payment history.
- Related dispatch navigation.

### P1-B2.4 — Payment Recording
**Status: PLANNED; NEEDS REVIEW BEFORE IMPLEMENTATION**

Expected functionality:
- Record a payment against an invoice.
- Amount.
- Payment date.
- Payment mode.
- Remarks.
- Customer/invoice association.
- Clear remaining balance display.
- Backend validation errors.
- Updated invoice status after successful payment.

The UI must not allow an amount greater than the current balance without relying on backend rejection as the only protection. Show the balance and provide immediate validation, while treating backend validation as authoritative.

### P1-B2.5 — Payment History and Management
**Status: PLANNED; NEEDS REVIEW BEFORE IMPLEMENTATION**

Expected functionality:
- Payment history.
- Payment details.
- Payment mode and date.
- Amount.
- Remarks.
- Appropriate permissions for existing deletion functionality.
- Clear audit implications.

Do not introduce a reversal workflow.

### P1-B2.6 — Invoice PDF
**Status: FUTURE REQUIREMENT; DESIGN NOT ACCEPTED**

The invoice model has a `pdf_path` field, but a complete PDF generation and retrieval workflow has not been approved.

Before implementation, decide:
- Invoice layout and branding.
- Tax presentation and calculations.
- Document numbering.
- File storage.
- PDF generation location.
- Download/preview permissions.
- Whether invoice content is immutable after issuance.
- Correction/reissue policy.

Do not assume that a `pdf_path` field means PDF functionality is complete.

---

# 18. FUTURE BUSINESS AND OPERATIONAL MODULES

These areas were part of the broader ERP vision, but their current implementation status and exact design require a fresh repository audit before work begins.

## 18.1 Purchase and Raw Material Management
**Status: PLANNED; NEEDS DESIGN REVIEW**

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
**Status: PARTIALLY IMPLEMENTED; NEEDS REVIEW**

Existing context:
- Recipe is connected to Product Master.
- Job Card material generation uses relative ratios.

Remaining questions:
- Are recipe versions controlled?
- Can recipes be approved?
- Are material quantities calculated from job card planned quantity?
- Are actual material issues recorded?
- Can actual consumption differ from standard consumption?
- How are wastage and process losses represented?
- Is stock deducted at issue or at production completion?
- How are material substitutions approved?

This must be resolved before claiming complete manufacturing material management.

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
**Status: FOUNDATION EXISTS; COVERAGE NEEDS REVIEW**

The activity log system has been used in several workflows.

A complete audit review should cover:
- Sales Order creation and status changes.
- Production request creation and changes.
- Job Card changes.
- Batch stage transitions.
- Inspection.
- Scrap resolution.
- Stock allocation.
- Packing.
- Rework.
- Dispatch.
- Invoice generation and changes.
- Payment creation and deletion.
- Purchase operations.

Audit logs should identify:
- User.
- Action.
- Module.
- Reference ID.
- Timestamp.
- Description.
- IP address where available.

Do not duplicate audit records or add redundant logging to already-covered operations.

## 18.6 Workforce and Machine Tracking
**Status: LIMITED / FUTURE SCOPE**

Current production batch records include:
- Machine name.
- Operator name.
- Shift.
- Start/end times.

Advanced workforce tracking is not a priority. The ERP should remain operationally lean unless a clear manufacturing requirement justifies expansion.

## 18.7 Customer Communication and Payment Reminders
**Status: PLANNED; NEEDS REVIEW**

Previously identified requirements:
- Credit terms such as 45 or 90 days.
- Automated payment reminders.
- Outstanding invoice visibility.

Future work:
- Due-date calculation.
- Overdue invoice identification.
- Reminder scheduling.
- Reminder history.
- Customer notification mechanism.
- Manual override and escalation.

The reminder mechanism should be designed after the invoice and payment UI/API work is stable.

---

# 19. DASHBOARDS AND MANAGEMENT UI

**Status: DEFERRED UNTIL OPERATIONAL WORKFLOWS ARE COMPLETE**

The user preference is to finish end-to-end ERP workflows before dashboard development.

Potential dashboards:

### Management Overview
- Sales order status.
- Pending production.
- Production completion.
- Quality rejection.
- Finished stock.
- Pending packing.
- Dispatch status.
- Outstanding invoices.
- Overdue payments.

### Production Overview
- Active job cards.
- Batch stage status.
- Machine/operator workload.
- Planned vs accepted quantities.
- Production delays.

### Stock Overview
- Available stock.
- Reserved stock.
- Packed stock.
- Rework stock.
- Scrap.
- Stock movement history.

### Finance Overview
- Total invoiced.
- Total received.
- Outstanding balance.
- Overdue invoices.
- Customer-wise balances.

All metrics must derive from existing transactional sources. Do not create a second source of truth for quantities or financial totals.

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

1. Inventory app has no dedicated tests reported; test coverage remains a gap.
2. SQLite does not provide PostgreSQL-style row-level locking. Production concurrency must be verified on the intended production database.
3. `proxy.ts` is the Next.js 16 convention; do not apply outdated middleware assumptions.
4. The Produced metric in an earlier frontend audit may not represent actual accepted production. Review its semantic definition.
5. The frontend packet client may contain obsolete `MOVE_TO_STOCK` typing. Verify and clean in a separately authorised stage.
6. Invoice PDF generation is not complete.
7. Tax handling is not fully verified as a complete invoice-level contract.
8. Payment deletion is supported and audited, but a dedicated reversal/credit-note process is not implemented.
9. Recipe/BOM and raw-material consumption require further integration review.
10. PostgreSQL concurrency testing remains deferred.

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
| 11 | Phase 3A | Approved and frozen |
| 12 | Phase 3B | Approved and frozen |
| 13 | Phase 3C | Approved and frozen |
| 14 | Phase 3D | Approved and frozen |
| 15 | Phase 3E Steps 1–5 | Approved and frozen |
| 16 | P0/P0.1 stabilisation | Approved and frozen |
| 17 | P1-A invoicing/payment audit | Reviewed |
| 18 | P1-B1 backend payment integrity | Approved and frozen |
| 19 | P1-B2.1 invoicing API client | Authorised; not started |
| 20 | P1-B2.2 invoice registry | Planned; needs review |
| 21 | P1-B2.3 invoice detail | Planned; needs review |
| 22 | P1-B2.4 payment recording UI | Planned; needs review |
| 23 | P1-B2.5 payment history UI | Planned; needs review |
| 24 | P1-B2.6 PDF generation | Planned; design needed |
| 25 | Purchase/raw material | Planned; design needed |
| 26 | Recipe/BOM and material consumption | Partial; needs review |
| 27 | Production planning/availability | Planned; design needed |
| 28 | Customer PO workflow | Planned; design needed |
| 29 | Audit coverage completion | Partial; needs review |
| 30 | Automated payment reminders | Planned |
| 31 | Management dashboards | Deferred |
| 32 | PostgreSQL/AWS deployment | Future deployment |
| 33 | Backup and operational infrastructure | Future deployment |

---

# 24. EXACT HANDOVER INSTRUCTIONS — WHERE TO RESUME

## Current freeze boundary

Do not reopen:
- P0/P0.1.
- Phase 3A–3D.
- Phase 3E Steps 1–5.
- Batch module.
- Inspection/rejection workflow.
- Dispatch Stage 1.
- P1-B1 invoicing/payment backend.

## Immediate next action

Start with:

**P1-B2.1 — Frontend Invoicing API Client and Contract Integration**

The implementation prompt has already been prepared.

### Required first steps in Antigravity

1. Open the existing `ERP-Veritas` repository.
2. Inspect the current Git working tree.
3. Read the existing invoicing backend serializers, views, URLs and models.
4. Read the dispatch invoice-generation implementation.
5. Read the current frontend dispatch client and invoice interfaces.
6. Follow the existing frontend API conventions.
7. Implement the dedicated invoicing client and TypeScript contracts.
8. Preserve the existing dispatch invoice-generation workflow.
9. Run TypeScript, lint/check and production build.
10. Submit the implementation report.

### Do not proceed to

- Invoice registry page.
- Invoice detail page.
- Payment UI.
- PDF implementation.
- Any backend modifications.

Wait for explicit review and approval after P1-B2.1.

## What counts as successful completion of P1-B2.1?

- Dedicated API client works with actual backend endpoints.
- All interfaces match real serializer output.
- Existing dispatch invoice generation remains functional.
- Payment recording can be called through the client.
- Backend validation errors are surfaced correctly.
- No mock financial data or fabricated endpoints exist.
- TypeScript and production build pass.
- No frozen workflow is modified.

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
20. Generate invoices only from actual dispatched quantities.
21. Support multiple invoices where applicable.
22. Record multiple payments against invoices.
23. Update outstanding balances correctly.
24. Provide payment history and auditability.
25. Support the agreed invoice document/PDF workflow.
26. Track outstanding and overdue payments.
27. Maintain consistent audit history.
28. Provide reliable operational reporting.
29. Pass regression and integration testing.
30. Complete production deployment, database migration, storage and backup setup.

# 26. FINAL STATUS SUMMARY

**Completed and frozen:**
- Core project foundation.
- Product Master.
- Core Sales/Production workflows.
- Batch workflow.
- Inspection and rejection.
- Packing foundations.
- Finished Stock.
- Dispatch workflow.
- Phase 3A–3E.
- P0/P0.1 stabilisation.
- P1-B1 backend invoice/payment integrity.

**Partially completed or requiring further review:**
- Customer Master UI/workflow completeness.
- Recipe/BOM integration.
- Material consumption.
- Inventory test coverage.
- Activity log coverage.
- Some frontend metric/type cleanup.
- Invoice tax and document contract.

**Next authorised implementation:**
- P1-B2.1 — Frontend Invoicing API Client and Contract Integration.

**Not yet authorised:**
- Invoice and payment pages.
- PDF generation.
- Purchase/raw-material module.
- Advanced planning.
- Customer PO workflow.
- Automated reminders.
- Dashboards.
- AWS/PostgreSQL deployment.

**Primary development rule:** Do not redesign or disturb completed workflows while completing the remaining modules. Continue from P1-B2.1, review each stage, freeze approved work, and proceed sequentially until the complete operational workflow is verified.
