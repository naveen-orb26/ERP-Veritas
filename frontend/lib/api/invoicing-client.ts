import { authenticatedBrowserFetch } from "./browser-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || ""

// =====================================================
// TYPE CONTRACTS
// =====================================================

export type InvoiceStatus = "UNPAID" | "PARTIAL" | "PAID"

export type PaymentMode = "CASH" | "BANK" | "UPI" | "CHEQUE"

export interface SalesInvoiceItem {
  id: number
  product: number
  product_name?: string
  quantity: number
  rate: string
  amount: string
  remarks?: string
}

export interface SalesInvoice {
  id: number
  invoice_number: string
  customer: number
  customer_name?: string
  dispatch: number | null
  sales_order: number | null
  invoice_date: string
  due_date: string | null
  total_amount: string
  amount_paid: string
  balance_due: string
  status: InvoiceStatus
  remarks: string
  items: SalesInvoiceItem[]
  created_at: string
}

export interface CreateInvoiceItemPayload {
  product: number
  quantity: number
  rate: string | number
  amount: string | number
  remarks?: string
}

export interface CreateInvoicePayload {
  invoice_number: string
  customer: number
  dispatch?: number | null
  sales_order?: number | null
  invoice_date?: string
  due_date?: string | null
  total_amount: string | number
  status?: InvoiceStatus
  remarks?: string
  items: CreateInvoiceItemPayload[]
}

export type UpdateInvoicePayload = Partial<CreateInvoicePayload>

export interface Payment {
  id: number
  customer: number
  customer_name?: string
  sales_invoice: number
  invoice_number?: string
  amount_paid: string
  payment_date: string
  payment_mode: PaymentMode
  remarks: string
  created_at: string
}

export interface RecordPaymentPayload {
  customer: number
  sales_invoice: number
  amount_paid: string | number
  payment_date?: string
  payment_mode: PaymentMode
  remarks?: string
}

export type UpdatePaymentPayload = Partial<RecordPaymentPayload>

// =====================================================
// UTILITIES & ERROR HANDLING
// =====================================================

export function extractErrorMessage(data: unknown): string {
  if (!data) return "An unexpected error occurred."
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
        const valStr = Array.isArray(v) ? v.join(", ") : typeof v === "object" ? JSON.stringify(v) : String(v)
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

export function getPaymentModeLabel(mode: PaymentMode | string): string {
  switch (mode) {
    case "CASH":
      return "Cash"
    case "BANK":
      return "Bank Transfer"
    case "UPI":
      return "UPI"
    case "CHEQUE":
      return "Cheque"
    default:
      return mode || "-"
  }
}

// =====================================================
// INVOICE API METHODS
// =====================================================

export async function getInvoices(params?: {
  customer?: number
  status?: InvoiceStatus
  dispatch?: number
  sales_order?: number
}): Promise<SalesInvoice[]> {
  const query = new URLSearchParams()
  if (params?.customer) query.set("customer", String(params.customer))
  if (params?.status) query.set("status", params.status)
  if (params?.dispatch) query.set("dispatch", String(params.dispatch))
  if (params?.sales_order) query.set("sales_order", String(params.sales_order))

  const queryString = query.toString() ? `?${query.toString()}` : ""
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/invoices/${queryString}`, {
    cache: "no-store",
  })

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new Error(extractErrorMessage(errorData) || "Failed to fetch invoices.")
  }

  const data = await response.json()
  return Array.isArray(data) ? data : data.results || []
}

export async function getInvoice(id: number | string): Promise<SalesInvoice> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/invoices/${id}/`, {
    cache: "no-store",
  })

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new Error(extractErrorMessage(errorData) || `Failed to fetch invoice #${id}.`)
  }

  return response.json()
}

export async function createInvoice(payload: CreateInvoicePayload): Promise<SalesInvoice> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/invoices/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  })

  const data = await response.json().catch(() => ({}))

  if (!response.ok) {
    throw new Error(extractErrorMessage(data) || "Failed to create invoice.")
  }

  return data
}

export async function updateInvoice(
  id: number | string,
  payload: UpdateInvoicePayload
): Promise<SalesInvoice> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/invoices/${id}/`, {
    method: "PATCH",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  })

  const data = await response.json().catch(() => ({}))

  if (!response.ok) {
    throw new Error(extractErrorMessage(data) || `Failed to update invoice #${id}.`)
  }

  return data
}

// =====================================================
// PAYMENT API METHODS
// =====================================================

export async function getPayments(params?: {
  sales_invoice?: number
  customer?: number
}): Promise<Payment[]> {
  const query = new URLSearchParams()
  if (params?.sales_invoice) query.set("sales_invoice", String(params.sales_invoice))
  if (params?.customer) query.set("customer", String(params.customer))

  const queryString = query.toString() ? `?${query.toString()}` : ""
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/payments/${queryString}`, {
    cache: "no-store",
  })

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new Error(extractErrorMessage(errorData) || "Failed to fetch payments.")
  }

  const data = await response.json()
  return Array.isArray(data) ? data : data.results || []
}

export async function getPayment(id: number | string): Promise<Payment> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/payments/${id}/`, {
    cache: "no-store",
  })

  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new Error(extractErrorMessage(errorData) || `Failed to fetch payment #${id}.`)
  }

  return response.json()
}

export async function recordPayment(payload: RecordPaymentPayload): Promise<Payment> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/payments/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  })

  const data = await response.json().catch(() => ({}))

  if (!response.ok) {
    throw new Error(extractErrorMessage(data) || "Failed to record payment.")
  }

  return data
}

export async function deletePayment(id: number | string): Promise<void> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/payments/${id}/`, {
    method: "DELETE",
  })

  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(extractErrorMessage(data) || `Failed to delete payment #${id}.`)
  }
}
