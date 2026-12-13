# Business workflows

How work moves through the ERP, as implemented. Rules behind each step are in [`../CLAUDE.md`](../CLAUDE.md)
§3 and §0.1 (owner decisions D1–D13). Minimum roles per action are in [api-contracts.md](api-contracts.md).

## 1. Order to Tally (the main flow)

```mermaid
flowchart TD
    SO[Sales order<br/>DRAFT → CONFIRMED] --> PR[Production request<br/>per order line]
    PR --> JC[Job card<br/>planned quantity]
    JC --> MAT[Raw materials<br/>copied from recipe, scaled, issued from store]
    JC --> B[Batches<br/>stages started / completed]
    B --> I[Inspection<br/>accepted + rejected]
    I -->|rejected| SC[Scrap log]
    I -->|accepted| P[Packets<br/>standard size, last one partial]
    P --> R{Line reconciliation}
    R -->|surplus| SUR[Customer decision:<br/>A accept excess / B keep as stock]
    R -->|shortage| SH[Waive, or shortage recovery job card]
    P --> D[Dispatch<br/>PREPARED → DISPATCHED → DELIVERED]
    D --> INV[Invoice draft<br/>order rate and GST]
    INV --> TALLY[Entered in Tally<br/>Tally number + date recorded]
    TALLY --> PAY[Due date from credit days<br/>reminders until marked paid]
```

1. **Sales order.** A manager creates the order with lines (product by SR number, quantity, rate; GST split from
   the company and customer states). The ordered quantity never changes afterwards; customer-approved changes
   move the *agreed fulfilment target* instead. Resuming a held order returns it to DRAFT for explicit
   re-approval.
2. **Production request and job card.** Each line gets a production request; a job card plans the quantity to
   make. Several job cards and batches may serve one line.
3. **Job card materials.** Lines are copied from the product's recipe. A staff member can change one material by
   +/− quantity or +/− %; every material scales in the same proportion. The store issues materials (oldest stock
   suggested first, split editable) and takes back what is unused. See §3.
4. **Batches and stages.** Each batch follows its routing, chosen by the development sample's mid code: `BTN`
   (buttons) runs Mixing → Casting → Turning → Polishing; every other product has a single Production stage.
   Stages are started and completed on the shop floor.
5. **Inspection.** After production is complete, inspection records accepted and rejected units. Rejected units
   always go to scrap.
6. **Packets.** Accepted units are packed in the product's standard packet size; only the last packet may be
   partial ([packing-specifications.md](packing-specifications.md)).
7. **Reconciliation.** Across all batches of a line:
   - *Surplus*: the customer either accepts the excess (Option A: target raised, excess billed at the agreed
     excess rate) or it is kept as finished stock (Option B).
   - *Shortage*: the customer may waive it (target reduced, with reference and notes), or a shortage recovery
     job card is created. An unresolved shortage stays visible.
8. **Dispatch.** Only packed, available quantity can be dispatched; partial and multiple dispatches are normal.
   A dispatch is PREPARED first and leaves the factory on "Confirm Dispatch" (DISPATCHED); delivery is confirmed
   separately. The order becomes FULFILLED only when the agreed target has actually been dispatched. If the
   customer wants everything together, goods simply stay packed: no placeholder dispatch is created.
9. **Invoice draft.** From a DISPATCHED or DELIVERED dispatch, the ERP drafts the invoice with the order rate and
   GST; only quantities may be reduced (within what was dispatched and not yet drafted).
10. **Tally.** Someone keys the draft into Tally and records the Tally invoice number and date ("Mark entered in
    Tally", from the dispatch page or `/invoices`).
11. **Payment.** The due date is the Tally invoice date plus the customer's credit days. Reminders appear before
    the due date (window set in the company master) and as overdue after it, until a manager marks the invoice
    paid. Payments themselves are accounted in Tally.

## 2. Finished stock and rework

```mermaid
flowchart LR
    SUR[Surplus kept as stock] --> FS[Finished stock packet<br/>IN_STOCK]
    FS -->|allocate to an order line| RES[RESERVED<br/>not yet packed or dispatched]
    RES -->|pack for the order| ORD[Order packet] --> D[Dispatch]
    FS -->|rework| RW[Rework operation<br/>process loss → QC] --> NEW[New accepted packets<br/>original provenance kept]
```

- Stock keeps its manufacturing origin (order line, job card, batch) for life; partial allocation or packing
  splits a packet and records parent and child.
- Rework consumes the source stock only once loss + QC rejected + QC accepted add up to the input quantity.

## 3. Raw materials: purchase to consumption

```mermaid
flowchart LR
    PO[Purchase order<br/>manager approves] --> GRN[Goods receipt<br/>DRAFT]
    GRN -->|manager approves| IN[Stock in<br/>per SM code and store]
    IN --> ST[(Store stock<br/>+ immutable ledger)]
    ST -->|issue to job card| OUT[Job card consumption]
    OUT -->|unused| RET[Return to the same lot]
    RET --> ST
    ST -. at or below minimum .-> AL[Low-stock alert<br/>suggested order ≥ MOQ]
    OUT -. not enough for open job cards .-> SH[Shortage alert<br/>oldest job card first]
```

- A goods receipt adds stock only when a manager approves it; quantities are converted to the raw material's
  base unit and capped at what is still pending on the purchase order. An approved receipt can be cancelled only
  while its stock is unused.
- Manual adjustments (opening stock, corrections) need a manager and a reason.
- Alerts stay open until the condition clears: a low-stock alert closes on an inward that lifts the material above
  its minimum stock; a shortage alert closes when stock covers the job card line, the line is fully issued, or the
  job card is completed or cancelled.

## 4. Who does what

| Role | Typical work |
|---|---|
| Staff | Data entry across operations: batches and stages, inspection, scrap, packets, packing, dispatch, goods receipt drafts, material issue/return. No prices, no analytics. |
| Manager | Decisions: orders and prices, customer surplus/shortage decisions, PO and GRN approval, stock allocation and rework start, invoice drafts, Tally references, paid/unpaid, stock adjustments, master data. |
| Board | Everything a manager does, plus the dashboard, the activity log and approving (or proposing) company profile changes with an admin. |
| Admin | Everything, plus users (`/users`). Company profile changes: admin and owner (board) together — one proposes, the other approves. |
