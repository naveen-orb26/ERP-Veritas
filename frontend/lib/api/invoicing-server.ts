import { authenticatedFetch } from "./server-client"
import type { SalesInvoice, Payment, InvoiceStatus } from "./invoicing-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || ""

export async function getInvoicesServer(params?: {
  customer?: number
  status?: InvoiceStatus
  dispatch?: number
  sales_order?: number
}): Promise<SalesInvoice[]> {
  try {
    const query = new URLSearchParams()
    if (params?.customer) query.set("customer", String(params.customer))
    if (params?.status) query.set("status", params.status)
    if (params?.dispatch) query.set("dispatch", String(params.dispatch))
    if (params?.sales_order) query.set("sales_order", String(params.sales_order))

    const queryString = query.toString() ? `?${query.toString()}` : ""
    const response = await authenticatedFetch(`${API_BASE_URL}/api/invoices/${queryString}`)

    if (!response.ok) {
      return []
    }

    const data = await response.json()
    return Array.isArray(data) ? data : data.results || []
  } catch {
    return []
  }
}

export async function getInvoiceServer(id: number | string): Promise<SalesInvoice | null> {
  try {
    const response = await authenticatedFetch(`${API_BASE_URL}/api/invoices/${id}/`)
    if (!response.ok) {
      return null
    }
    return response.json()
  } catch {
    return null
  }
}

export async function getPaymentsServer(params?: {
  sales_invoice?: number
  customer?: number
}): Promise<Payment[]> {
  try {
    const query = new URLSearchParams()
    if (params?.sales_invoice) query.set("sales_invoice", String(params.sales_invoice))
    if (params?.customer) query.set("customer", String(params.customer))

    const queryString = query.toString() ? `?${query.toString()}` : ""
    const response = await authenticatedFetch(`${API_BASE_URL}/api/payments/${queryString}`)

    if (!response.ok) {
      return []
    }

    const data = await response.json()
    return Array.isArray(data) ? data : data.results || []
  } catch {
    return []
  }
}
