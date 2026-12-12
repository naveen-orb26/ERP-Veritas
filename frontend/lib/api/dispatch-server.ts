import {
  authenticatedFetch,
} from "./server-client"
import type { InvoiceInfo } from "./dispatch-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function getDispatches() {
  const response = await authenticatedFetch(
    `${API_BASE_URL}/api/dispatch/`
  )

  if (!response.ok) {
    throw new Error("Failed to fetch dispatches.")
  }

  return response.json()
}

export async function getDispatch(id: number | string) {
  const response = await authenticatedFetch(
    `${API_BASE_URL}/api/dispatch/${id}/`
  )

  if (!response.ok) {
    throw new Error("Failed to fetch dispatch.")
  }

  return response.json()
}

export async function getDispatchPreview(salesOrderId: number) {
  const response = await authenticatedFetch(
    `${API_BASE_URL}/api/sales-orders/${salesOrderId}/dispatch-preview/`
  )

  if (!response.ok) {
    throw new Error("Failed to fetch dispatch preview.")
  }

  return response.json()
}

export async function getInvoicesServer(): Promise<InvoiceInfo[]> {
  try {
    const response = await authenticatedFetch(
      `${API_BASE_URL}/api/invoices/`
    )

    if (!response.ok) {
      return []
    }

    const data = await response.json()
    return Array.isArray(data) ? data : (data.results || [])
  } catch {
    return []
  }
}
