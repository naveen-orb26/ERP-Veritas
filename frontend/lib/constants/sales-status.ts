/**
 * Sales Order Status Constants and Transition Definitions
 *
 * Distinguishes canonical Django backend statuses from UI/extended statuses.
 */

// 1. Canonical Django backend SalesOrder.STATUS_CHOICES (backend/sales/models.py)
export type BackendSalesOrderStatus =
  | "DRAFT"
  | "CONFIRMED"
  | "IN_PRODUCTION"
  | "QC_PENDING"
  | "READY_TO_DISPATCH"
  | "PARTIALLY_DISPATCHED"
  | "DISPATCHED"
  | "CLOSED"
  | "ON_HOLD"
  | "CANCELLED"

// 2. UI-only or commercial billing/payment statuses
// (tracked via SalesInvoice/Payment models or legacy UI states)
export type UIBillingStatus =
  | "READY_FOR_DISPATCH" // alias for READY_TO_DISPATCH
  | "INVOICED"
  | "PARTIALLY_PAID"
  | "PAID"

// 3. Combined status type for frontend consumers
export type SalesOrderStatus = BackendSalesOrderStatus | UIBillingStatus

/**
 * Valid transitions for Sales Orders according to backend business rules
 * (backend/sales/views.py and backend/sales/models.py).
 */
export const SALES_ORDER_TRANSITIONS: Record<
  BackendSalesOrderStatus,
  BackendSalesOrderStatus[]
> = {
  DRAFT: [
    "CONFIRMED",
    "CANCELLED",
  ],

  CONFIRMED: [
    "IN_PRODUCTION",
    "CANCELLED",
  ],

  IN_PRODUCTION: [
    "QC_PENDING",
    "CANCELLED",
  ],

  QC_PENDING: [
    "READY_TO_DISPATCH",
    "CANCELLED",
  ],

  READY_TO_DISPATCH: [
    "PARTIALLY_DISPATCHED",
    "DISPATCHED",
    "CANCELLED",
  ],

  PARTIALLY_DISPATCHED: [
    "DISPATCHED",
    "CLOSED",
    "CANCELLED",
  ],

  DISPATCHED: [
    "CLOSED",
  ],

  ON_HOLD: [
    "DRAFT", // Resume action sets status back to DRAFT
  ],

  CLOSED: [],

  CANCELLED: [],
}

/**
 * Extended UI transitions including billing lifecycle states
 */
export const EXTENDED_UI_ORDER_TRANSITIONS: Record<
  string,
  string[]
> = {
  ...SALES_ORDER_TRANSITIONS,
  READY_FOR_DISPATCH: [
    "PARTIALLY_DISPATCHED",
    "DISPATCHED",
    "CANCELLED",
  ],
  DISPATCHED: [
    "CLOSED",
    "INVOICED",
  ],
  INVOICED: [
    "PARTIALLY_PAID",
    "PAID",
    "CLOSED",
  ],
  PARTIALLY_PAID: [
    "PAID",
    "CLOSED",
  ],
  PAID: [
    "CLOSED",
  ],
}

/**
 * Check if a status transition is permitted.
 */
export function canTransitionStatus(
  from: SalesOrderStatus | string,
  to: SalesOrderStatus | string
): boolean {
  const transitions = EXTENDED_UI_ORDER_TRANSITIONS[from] || []
  return transitions.includes(to)
}
