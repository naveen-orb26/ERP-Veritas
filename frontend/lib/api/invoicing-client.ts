import { authenticatedBrowserFetch } from "./browser-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || ""

// =====================================================
// TALLY INVOICE DRAFTS
// =====================================================
// Tally is the system of record for invoices and payments.
// The ERP produces drafts from actual dispatches; someone keys each draft
// into Tally and records the Tally invoice number/date here.
//
// Contracts mirror backend/invoicing/serializers.py exactly.
// Drafts are created only via POST /api/dispatch/{id}/generate-invoice/
// (see generateInvoiceForDispatch in dispatch-client.ts).

export type InvoiceDraftStatus = "DRAFT" | "POSTED_TO_TALLY"

/**
 * Payment status. Payments are accounted in Tally; a manager marks a Tally
 * invoice paid/unpaid here so the ERP can remind (PARTIAL only comes from
 * legacy P1-B1 payment records).
 */
export type InvoicePaymentStatus = "UNPAID" | "PARTIAL" | "PAID"

export type PaymentMode = "CASH" | "BANK" | "UPI" | "CHEQUE"

/** Decimal values are serialized by DRF as strings, e.g. "1120.00". */
export interface SalesInvoiceItem {
  id: number
  dispatch_item: number | null
  sales_order_line: number | null
  product: number
  product_name: string
  sr_number: string
  hsn_code: string
  quantity: number
  rate: string
  amount: string
  gst_percentage: string
  cgst_amount: string
  sgst_amount: string
  igst_amount: string
  tax_amount: string
  total_amount: string
  is_approved_excess: boolean
  remarks: string
}

export interface SalesInvoice {
  id: number
  invoice_number: string
  customer: number
  customer_name: string
  dispatch: number | null
  dispatch_number: string | null
  sales_order: number | null
  sales_order_number: string | null
  invoice_date: string
  due_date: string | null
  taxable_amount: string
  tax_amount: string
  total_amount: string
  amount_paid: string
  balance_due: string
  status: InvoicePaymentStatus
  draft_status: InvoiceDraftStatus
  tally_invoice_number: string
  tally_invoice_date: string | null
  posted_to_tally_at: string | null
  posted_to_tally_by: number | null
  posted_to_tally_by_email: string | null
  created_by: number | null
  created_by_email: string | null
  remarks: string
  items: SalesInvoiceItem[]
  created_at: string
  /** Customer credit days when entered in Tally; due_date = tally date + this. */
  credit_days: number | null
  paid_on: string | null
  payment_marked_at: string | null
  payment_marked_by_email: string | null
  payment_remarks: string
  /** Days past due while unpaid (0 otherwise), from the backend. */
  days_overdue: number
}

/** GET /api/invoices/summary/ — counts and totals (strings) for the same filters. */
export interface InvoiceRegisterSummary {
  drafts: string
  drafts_total: string
  unpaid: string
  unpaid_total: string
  overdue: string
  overdue_total: string
  paid: string
  paid_total: string
  no_due_date: string
}

export interface MarkInvoicePaymentPayload {
  paid: boolean
  /** YYYY-MM-DD; required when paid */
  paid_on?: string | null
  remarks?: string
}

export interface InvoiceFilters {
  dispatch?: number
  sales_order?: number
  customer?: number
  draft_status?: InvoiceDraftStatus
  payment_status?: "PAID" | "UNPAID"
  overdue?: boolean
}

export interface AdjustInvoiceQuantitiesPayload {
  items: { dispatch_item: number; quantity: number }[]
}

export interface MarkPostedToTallyPayload {
  tally_invoice_number: string
  /** YYYY-MM-DD, not in the future */
  tally_invoice_date: string
}

// Payments (P1-B1 backend). Deferred: payments are tracked in Tally.
export interface Payment {
  id: number
  customer: number
  sales_invoice: number
  amount_paid: string
  payment_date: string
  payment_mode: PaymentMode
  remarks: string
  created_at: string
}

// =====================================================
// UTILITIES & ERROR HANDLING
// =====================================================

export function extractErrorMessage(data: unknown): string {
  if (!data) return "An unexpected error occurred."
  if (data instanceof Error) return data.message
  if (typeof data === "string") return data
  if (typeof data === "object") {
    const obj = data as Record<string, unknown>
    if (obj.detail) {
      return Array.isArray(obj.detail) ? obj.detail.join(", ") : String(obj.detail)
    }
    if (obj.__all__) {
      return Array.isArray(obj.__all__) ? obj.__all__.join(", ") : String(obj.__all__)
    }
    if (obj.non_field_errors) {
      return Array.isArray(obj.non_field_errors)
        ? obj.non_field_errors.join(", ")
        : String(obj.non_field_errors)
    }
    const messages = Object.entries(obj)
      .map(([k, v]) => {
        const valStr = Array.isArray(v)
          ? v.map((x) => (typeof x === "object" ? JSON.stringify(x) : String(x))).join(", ")
          : typeof v === "object"
            ? JSON.stringify(v)
            : String(v)
        return `${k}: ${valStr}`
      })
      .join("; ")
    if (messages) return messages
  }
  return JSON.stringify(data)
}

export function formatCurrency(amount: string | number | null | undefined): string {
  if (amount === null || amount === undefined || amount === "") return "₹0.00"
  const num = typeof amount === "string" ? parseFloat(amount) : amount
  if (isNaN(num)) return `₹${amount}`
  return `₹${num.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
}

export function getDraftStatusLabel(status: InvoiceDraftStatus | string): string {
  switch (status) {
    case "DRAFT":
      return "Draft — not yet in Tally"
    case "POSTED_TO_TALLY":
      return "Entered in Tally"
    default:
      return status || "-"
  }
}

export function buildInvoiceQuery(filters?: InvoiceFilters): string {
  const query = new URLSearchParams()
  if (filters?.dispatch) query.set("dispatch", String(filters.dispatch))
  if (filters?.sales_order) query.set("sales_order", String(filters.sales_order))
  if (filters?.customer) query.set("customer", String(filters.customer))
  if (filters?.draft_status) query.set("draft_status", filters.draft_status)
  if (filters?.payment_status) query.set("payment_status", filters.payment_status)
  if (filters?.overdue) query.set("overdue", "1")
  const qs = query.toString()
  return qs ? `?${qs}` : ""
}

async function readJsonOrThrow<T>(response: Response, fallback: string): Promise<T> {
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(extractErrorMessage(data) || fallback)
  }
  return data as T
}

// =====================================================
// INVOICE DRAFT API
// =====================================================

export async function getInvoices(filters?: InvoiceFilters): Promise<SalesInvoice[]> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/invoices/${buildInvoiceQuery(filters)}`,
    { cache: "no-store" }
  )
  const data = await readJsonOrThrow<SalesInvoice[] | { results?: SalesInvoice[] }>(
    response,
    "Failed to fetch invoice drafts."
  )
  return Array.isArray(data) ? data : data.results || []
}

export async function getInvoice(id: number | string): Promise<SalesInvoice> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/invoices/${id}/`, {
    cache: "no-store",
  })
  return readJsonOrThrow<SalesInvoice>(response, `Failed to fetch invoice #${id}.`)
}

/** DRAFT only. Quantities are capped by dispatched-but-unbilled units (backend enforced). */
export async function adjustInvoiceQuantities(
  id: number | string,
  payload: AdjustInvoiceQuantitiesPayload
): Promise<SalesInvoice> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/invoices/${id}/adjust-quantities/`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }
  )
  return readJsonOrThrow<SalesInvoice>(response, "Failed to adjust invoice quantities.")
}

/** Marks a draft as entered in Tally, or corrects the Tally reference of a posted one. */
export async function markInvoicePostedToTally(
  id: number | string,
  payload: MarkPostedToTallyPayload
): Promise<SalesInvoice> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/invoices/${id}/mark-posted/`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }
  )
  return readJsonOrThrow<SalesInvoice>(response, "Failed to record Tally invoice reference.")
}

/** DRAFT only. Releases its quantities so a new draft can be generated. */
export async function deleteInvoiceDraft(id: number | string): Promise<void> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/invoices/${id}/`, {
    method: "DELETE",
  })
  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(extractErrorMessage(data) || `Failed to delete invoice draft #${id}.`)
  }
}

/** Tally invoices only. Marks paid (with date) or back to unpaid; closes/reopens reminders. */
export async function markInvoicePayment(
  id: number | string,
  payload: MarkInvoicePaymentPayload
): Promise<SalesInvoice> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/invoices/${id}/mark-payment/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  })
  return readJsonOrThrow<SalesInvoice>(response, "Failed to record payment status.")
}
