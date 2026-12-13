import { authenticatedFetch } from "./server-client"
import {
  buildInvoiceQuery,
  type InvoiceFilters,
  type InvoiceRegisterSummary,
  type SalesInvoice,
} from "./invoicing-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || ""

export async function getInvoicesServer(filters?: InvoiceFilters): Promise<SalesInvoice[]> {
  try {
    const response = await authenticatedFetch(
      `${API_BASE_URL}/api/invoices/${buildInvoiceQuery(filters)}`
    )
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

export async function getInvoiceSummaryServer(filters?: InvoiceFilters): Promise<InvoiceRegisterSummary | null> {
  try {
    const response = await authenticatedFetch(
      `${API_BASE_URL}/api/invoices/summary/${buildInvoiceQuery(filters)}`
    )
    if (!response.ok) return null
    return response.json()
  } catch {
    return null
  }
}
