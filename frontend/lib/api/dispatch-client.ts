import {
  authenticatedBrowserFetch,
} from "./browser-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export interface DispatchPacketInfo {
  id: number
  packet: number
  packet_number: string
  batch_number: string
  quantity: number
}

export interface DispatchItemInfo {
  id: number
  dispatch: number
  sales_order_line: number
  product?: number
  product_name: string
  sr_number: string
  ordered_quantity: number
  packed_quantity: number
  already_dispatched: number
  remaining_to_dispatch: number
  dispatched_quantity: number
  allocated_quantity?: number
  remarks?: string
  packets: DispatchPacketInfo[]
}

export interface DispatchInfo {
  id: number
  dispatch_number: string | null
  sales_order: number
  sales_order_number: string
  customer_name: string
  awb_number: string
  transporter: string
  delivery_partner?: string | null
  vehicle_number?: string | null
  dispatch_date: string
  remarks?: string
  status: "PREPARED" | "DISPATCHED" | "DELIVERED"
  delivered_date?: string | null
  delivery_proof_ref?: string
  delivery_notes?: string
  total_quantity: number
  created_at: string
  items: DispatchItemInfo[]
}

export interface InvoiceItemInfo {
  id: number
  product: number
  product_name?: string
  quantity: number
  rate: string
  amount: string
  remarks?: string
}

export interface InvoiceInfo {
  id: number
  invoice_number: string
  customer: number
  dispatch?: number | null
  sales_order?: number | null
  invoice_date: string
  due_date?: string | null
  total_amount: string
  amount_paid?: string
  balance_due?: string
  status: "UNPAID" | "PARTIAL" | "PAID"
  remarks?: string
  items: InvoiceItemInfo[]
  created_at: string
}

export function extractErrorMessage(data: any): string {
  if (!data) return "An unexpected error occurred."
  if (typeof data === "string") return data
  if (data.detail) {
    return Array.isArray(data.detail) ? data.detail.join(", ") : String(data.detail)
  }
  if (data.__all__) {
    return Array.isArray(data.__all__) ? data.__all__.join(", ") : String(data.__all__)
  }
  if (typeof data === "object") {
    const messages = Object.entries(data)
      .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : String(v)}`)
      .join("; ")
    if (messages) return messages
  }
  return JSON.stringify(data)
}

export async function createDispatch(
  payload: any
): Promise<DispatchInfo> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/dispatch/`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    }
  )

  const data = await response.json().catch(() => ({}))

  if (!response.ok) {
    throw new Error(
      extractErrorMessage(data) || "Failed to create dispatch."
    )
  }

  return data
}

export async function markDispatched(
  dispatchId: number | string
): Promise<DispatchInfo> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/dispatch/${dispatchId}/dispatch/`,
    {
      method: "POST",
    }
  )

  const data = await response.json().catch(() => ({}))

  if (!response.ok) {
    throw new Error(
      extractErrorMessage(data) || "Failed to confirm dispatch."
    )
  }

  return data
}

export async function generateInvoiceForDispatch(
  dispatchId: number | string,
  remarks: string = ""
): Promise<InvoiceInfo> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/dispatch/${dispatchId}/generate-invoice/`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ remarks }),
    }
  )

  const data = await response.json().catch(() => ({}))

  if (!response.ok) {
    throw new Error(
      extractErrorMessage(data) || "Failed to generate sales invoice."
    )
  }

  return data
}

export async function confirmDelivery(
  dispatchId: number | string,
  payload: {
    delivered_date?: string
    delivery_proof_ref?: string
    notes?: string
  }
): Promise<DispatchInfo> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/dispatch/${dispatchId}/confirm-delivery/`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    }
  )

  const data = await response.json().catch(() => ({}))

  if (!response.ok) {
    throw new Error(
      extractErrorMessage(data) || "Failed to confirm delivery."
    )
  }

  return data
}

export async function getInvoices(): Promise<InvoiceInfo[]> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/invoices/`,
    {
      cache: "no-store",
    }
  )

  if (!response.ok) {
    return []
  }

  return response.json()
}
