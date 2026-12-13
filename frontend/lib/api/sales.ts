import type { ProductionListSerializer } from "./generated-types"
const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL

// =====================================================
// CREATE SALES ORDER
// =====================================================

export async function
createSalesOrder(
  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/sales-orders/`,

      {

        method: "POST",

        credentials: "include",

        headers: {

          "Content-Type":
            "application/json",
        },

        body: JSON.stringify(
          data
        ),
      }
    )

  if (!response.ok) {

    const error =
      await response.json()

    console.log(error)

    throw new Error(
      "Failed to create sales order"
    )
  }

  return response.json()
}

// =====================================================
// UPDATE SALES ORDER
// =====================================================

export async function
updateSalesOrder(

  id: string | number,

  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/sales-orders/${id}/`,

      {

        method: "PUT",

        credentials: "include",

        headers: {

          "Content-Type":
            "application/json",
        },

        body: JSON.stringify(
          data
        ),
      }
    )

  if (!response.ok) {

    const error =
      await response.json()

    console.log(error)

    throw new Error(
      "Failed to update sales order"
    )
  }

  return response.json()
}

// =====================================================
// SALES ORDER ACTIONS
// =====================================================

export async function
salesOrderAction(

  id: string,

  action: string
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/sales-orders/${id}/${action}/`,

      {

        method: "POST",

        credentials: "include",
      }
    )

  if (!response.ok) {

    throw new Error(
      `Failed to ${action}`
    )
  }

  return response.json()
}

// =====================================================
// SALES ORDER LINE RECONCILIATION & SURPLUS / SHORTAGE RESOLUTION
// =====================================================

export interface OrderLineReconciliation {
  order_line_id: number
  order_id: number
  order_number: string
  customer_name: string
  product_id: number
  product_name: string
  sr_number: string
  ordered_quantity: number
  agreed_fulfilment_quantity: number
  unit_price: string
  agreed_excess_unit_price: string | null
  cumulative_accepted_quantity: number
  cumulative_rejected_quantity: number
  active_planned_production_quantity: number
  has_pending_production: boolean
  commercial_surplus_quantity: number
  unresolved_surplus_quantity: number
  commercial_shortage_quantity: number
  outstanding_unproduced_quantity: number
  surplus_pending_decision: boolean
  order_packed_quantity: number
  stock_surplus_packed_quantity: number
  dispatched_quantity: number
  remaining_to_pack: number
  fulfilment_status: string
  customer_approval_ref: string | null
  customer_approval_notes: string | null
  approved_by: string | null
  approved_at: string | null
  approval_reason: string | null
  available_actions: Array<
    | "APPROVE_EXCESS"
    | "RETAIN_AS_STOCK"
    | "WAIVE_SHORTAGE"
    | "CREATE_SHORTAGE_RECOVERY"
    | "CLOSE_PRODUCTION"
    | "REOPEN_PRODUCTION"
  >
}

export type ShortageDecisionPayload =
  | {
      decision: "WAIVE_SHORTAGE"
      customer_approval_ref: string
      notes: string
      waived_quantity?: number
    }
  | {
      decision: "CREATE_SHORTAGE_RECOVERY"
      planned_quantity?: number
      parent_job_card_id?: number
      remarks?: string
    }
  | {
      decision: "CLOSE_PRODUCTION"
      reason?: string
    }
  | {
      decision: "REOPEN_PRODUCTION"
      reason?: string
    }

export async function getOrderLineReconciliation(
  orderLineId: string | number
): Promise<OrderLineReconciliation> {
  const response = await fetch(
    `${API_BASE_URL}/api/sales-order-lines/${orderLineId}/reconciliation/`,
    {
      method: "GET",
      credentials: "include",
    }
  )

  if (!response.ok) {
    throw new Error("Failed to fetch order line reconciliation")
  }

  return response.json()
}

export async function resolveOrderSurplus(
  orderLineId: string | number,
  payload: {
    decision: "APPROVE_EXCESS" | "RETAIN_AS_STOCK"
    customer_approval_ref?: string
    customer_approval_notes?: string
    approved_excess_quantity?: number
    agreed_excess_unit_price?: number | string
    approval_reason?: string
    notes?: string
    units_per_packet?: number
  }
) {
  const response = await fetch(
    `${API_BASE_URL}/api/sales-order-lines/${orderLineId}/resolve-surplus/`,
    {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    }
  )

  if (!response.ok) {
    const errorData = await response.json().catch(() => null)
    const msg = errorData?.detail
      ? Array.isArray(errorData.detail)
        ? errorData.detail.join(", ")
        : errorData.detail
      : "Failed to resolve commercial surplus"
    throw new Error(msg)
  }

  return response.json()
}

export async function resolveOrderShortage(
  orderLineId: string | number,
  payload: ShortageDecisionPayload
) {
  const response = await fetch(
    `${API_BASE_URL}/api/sales-order-lines/${orderLineId}/resolve-shortage/`,
    {
      method: "POST",
      credentials: "include",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    }
  )

  if (!response.ok) {
    const errorData = await response.json().catch(() => null)
    let msg = "Failed to resolve commercial shortage"
    if (errorData?.detail) {
      msg = Array.isArray(errorData.detail)
        ? errorData.detail.join(", ")
        : typeof errorData.detail === "object"
        ? JSON.stringify(errorData.detail)
        : errorData.detail
    } else if (typeof errorData === "object" && errorData !== null) {
      msg = Object.entries(errorData)
        .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`)
        .join("; ")
    }
    throw new Error(msg)
  }

  return response.json()
}

export async function getJobCardsForSalesLine(
  orderLineId: string | number
): Promise<ProductionListSerializer[]> {
  const response = await fetch(
    `${API_BASE_URL}/api/production/?sales_order_line=${orderLineId}`,
    {
      method: "GET",
      credentials: "include",
    }
  )

  if (!response.ok) {
    return []
  }

  const data = await response.json()
  return Array.isArray(data) ? data : data.results || []
}
