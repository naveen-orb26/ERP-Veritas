import { authenticatedBrowserFetch } from "./browser-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || ""

export interface FinishedStockPacket {
  id: number
  packet: number // Primary key of underlying Packet
  packet_number: string
  product_name: string
  customer_name: string | null
  quantity: number
  quality_grade: string
  allocation_type: string
  added_to_stock_date: string
  status: "IN_STOCK" | "RESERVED" | "UNDER_REWORK" | "CONSUMED" | string
}

export interface PacketDetail {
  id: number
  packet_number: string
  packet_sequence?: number
  units_in_packet: number
  quality_grade: string
  quality_grade_display?: string
  status: "AVAILABLE" | "IN_STOCK" | "DISPATCHED" | string
  allocation_type: "ORDER" | "PROJECTION" | "STOCK" | string
  reservation_status: "UNRESERVED" | "RESERVED" | "UNDER_REWORK" | string
  is_split_packet: boolean
  is_partial_packet?: boolean
  is_rejected_recovery?: boolean
  manufacture_date?: string
  inspection?: number
  inspection_id?: number
  batch?: number
  batch_number?: string
  job_card_number?: string
  product?: number
  product_name?: string
  customer_name?: string | null
  sales_order_line?: number | null // Destination Sales Order Line
  sales_order_number?: string | null // Destination Sales Order Number
  parent_packet?: number | null // Parent Packet ID if split
  originating_sales_order_line?: number | null
  originating_job_card?: number | null
  originating_batch?: number | null
  label_data?: unknown
  qr_code_svg?: string | null
  remarks?: string | null
  created_at?: string
  updated_at?: string
}

export interface FinishedStockMovement {
  id: number
  product: number
  packet: number | null // Packet FK
  created_by: number | null
  movement_type:
    | "SURPLUS_IN"
    | "STOCK_OUT"
    | "RETURN_IN"
    | "RETURN_OUT"
    | "ALLOCATED_TO_ORDER"
    | "RELEASED_FROM_ALLOCATION"
    | "SENT_TO_REWORK"
    | "REWORK_CANCELLED"
    | "REWORK_CONSUMED"
    | "DISPATCHED"
    | string
  quantity: number
  date: string
  reference_id: number | null
  remarks: string
}

export type StockBusinessState =
  | "AVAILABLE_STOCK"
  | "RESERVED_AWAITING_PACKING"
  | "PACKED_AWAITING_DISPATCH"
  | "DISPATCHED"
  | "CONSUMED"
  | "UNDER_REWORK"
  | "UNKNOWN_EXCEPTION"

export interface StockClassification {
  key: StockBusinessState
  label: string
  description: string
  badgeClass: string
  dotClass: string
}

export function classifyStockState(item: {
  status: string
  allocation_type: string
  physical_status?: string
  reservation_status?: string
}): StockClassification {
  const { status, allocation_type, physical_status, reservation_status } = item

  // 1. Physical dispatch confirmed on Packet model
  if (physical_status === "DISPATCHED") {
    return {
      key: "DISPATCHED",
      label: "Dispatched",
      description: "Physically dispatched and confirmed fulfilled",
      badgeClass: "border-blue-500/30 bg-blue-500/10 text-blue-400",
      dotClass: "bg-blue-400",
    }
  }

  // 2. Stock record marked CONSUMED without confirmed customer dispatch
  if (status === "CONSUMED") {
    return {
      key: "CONSUMED",
      label: "Consumed",
      description: "Stock record marked consumed (e.g. internal usage, rework consumption, or fulfillment)",
      badgeClass: "border-zinc-500/30 bg-zinc-500/10 text-zinc-400",
      dotClass: "bg-zinc-400",
    }
  }

  // 3. Under Rework
  if (status === "UNDER_REWORK" || reservation_status === "UNDER_REWORK") {
    return {
      key: "UNDER_REWORK",
      label: "Under Rework",
      description: "Undergoing physical rework processing",
      badgeClass: "border-amber-500/30 bg-amber-500/10 text-amber-400",
      dotClass: "bg-amber-400",
    }
  }

  // 4. In Stock on shelf (Available stock record)
  if (status === "IN_STOCK" && allocation_type === "STOCK") {
    // If physical/reservation details are known (from Packet detail), verify consistency
    if (physical_status && physical_status !== "AVAILABLE") {
      return {
        key: "UNKNOWN_EXCEPTION",
        label: "State Inconsistency",
        description: `Inconsistent: Stock record is IN_STOCK but physical packet status is '${physical_status}'`,
        badgeClass: "border-rose-500/30 bg-rose-500/10 text-rose-400",
        dotClass: "bg-rose-400",
      }
    }
    if (reservation_status && reservation_status !== "UNRESERVED") {
      return {
        key: "UNKNOWN_EXCEPTION",
        label: "State Inconsistency",
        description: `Inconsistent: Stock record is IN_STOCK but reservation status is '${reservation_status}'`,
        badgeClass: "border-rose-500/30 bg-rose-500/10 text-rose-400",
        dotClass: "bg-rose-400",
      }
    }
    return {
      key: "AVAILABLE_STOCK",
      label: "Available Stock",
      description: "In warehouse finished stock, unreserved on shelf",
      badgeClass: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
      dotClass: "bg-emerald-400",
    }
  }

  // 5. Reserved awaiting packing: Allocated to order line, not yet packed
  if (status === "RESERVED" && allocation_type === "STOCK") {
    if (physical_status && physical_status !== "AVAILABLE") {
      return {
        key: "UNKNOWN_EXCEPTION",
        label: "State Inconsistency",
        description: `Inconsistent: Stock record is RESERVED but physical packet status is '${physical_status}'`,
        badgeClass: "border-rose-500/30 bg-rose-500/10 text-rose-400",
        dotClass: "bg-rose-400",
      }
    }
    if (reservation_status && reservation_status !== "RESERVED") {
      return {
        key: "UNKNOWN_EXCEPTION",
        label: "State Inconsistency",
        description: `Inconsistent: Stock record is RESERVED but reservation status is '${reservation_status}'`,
        badgeClass: "border-rose-500/30 bg-rose-500/10 text-rose-400",
        dotClass: "bg-rose-400",
      }
    }
    return {
      key: "RESERVED_AWAITING_PACKING",
      label: "Reserved Awaiting Packing",
      description: "Allocated to order line; awaiting physical packing",
      badgeClass: "border-purple-500/30 bg-purple-500/10 text-purple-400",
      dotClass: "bg-purple-400",
    }
  }

  // 6. Packed awaiting dispatch: Packed from stock into order allocation
  if (status === "RESERVED" && allocation_type === "ORDER") {
    if (physical_status && physical_status !== "AVAILABLE") {
      return {
        key: "UNKNOWN_EXCEPTION",
        label: "State Inconsistency",
        description: `Inconsistent: Packet is packed for order but physical packet status is '${physical_status}'`,
        badgeClass: "border-rose-500/30 bg-rose-500/10 text-rose-400",
        dotClass: "bg-rose-400",
      }
    }
    if (reservation_status && reservation_status !== "RESERVED") {
      return {
        key: "UNKNOWN_EXCEPTION",
        label: "State Inconsistency",
        description: `Inconsistent: Packet is packed for order but reservation status is '${reservation_status}'`,
        badgeClass: "border-rose-500/30 bg-rose-500/10 text-rose-400",
        dotClass: "bg-rose-400",
      }
    }
    return {
      key: "PACKED_AWAITING_DISPATCH",
      label: "Packed Awaiting Dispatch",
      description: "Physically packed for destination order; awaiting dispatch",
      badgeClass: "border-cyan-500/30 bg-cyan-500/10 text-cyan-400",
      dotClass: "bg-cyan-400",
    }
  }

  // 7. Unknown / Inconsistent exception combination
  return {
    key: "UNKNOWN_EXCEPTION",
    label: "Unknown / Exception",
    description: `Non-standard combination: status='${status}', allocation='${allocation_type}'`,
    badgeClass: "border-rose-500/30 bg-rose-500/10 text-rose-400",
    dotClass: "bg-rose-400",
  }
}

export const MOVEMENT_TYPE_LABELS: Record<string, string> = {
  SURPLUS_IN: "Surplus Retained to Stock",
  STOCK_OUT: "Reserved Stock Packed (Out)",
  RETURN_IN: "Return In",
  RETURN_OUT: "Return Out",
  ALLOCATED_TO_ORDER: "Allocated to Order",
  RELEASED_FROM_ALLOCATION: "Released from Allocation",
  SENT_TO_REWORK: "Sent to Rework",
  REWORK_CANCELLED: "Rework Cancelled",
  REWORK_CONSUMED: "Rework Consumed",
  DISPATCHED: "Dispatched",
}

export function formatMovementType(type: string): string {
  return MOVEMENT_TYPE_LABELS[type] || type.replace(/_/g, " ")
}

export async function getFinishedStock(): Promise<FinishedStockPacket[]> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/stock/`)
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new Error(errorData.detail || "Failed to load finished stock.")
  }
  return response.json()
}

export async function getFinishedStockDetail(id: number | string): Promise<FinishedStockPacket> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/stock/${id}/`)
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new Error(errorData.detail || `Failed to load finished stock packet #${id}.`)
  }
  return response.json()
}

export async function getPacketDetail(packetId: number | string): Promise<PacketDetail> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/packets/${packetId}/`)
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new Error(errorData.detail || `Failed to load packet details for #${packetId}.`)
  }
  return response.json()
}

export interface SalesOrderLineSummary {
  id: number
  sales_order: number
  order_number: string
  customer_name: string
  product: number // Product ID
  sr_number: string
  product_name: string
  quantity: number
  agreed_fulfilment_quantity: number | null
  fulfilment_status: string
  order_packed_quantity: number
  is_production_closed: boolean
  is_shortage_waived: boolean
}

export async function getSalesOrderLines(): Promise<SalesOrderLineSummary[]> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/sales-order-lines/`)
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new Error(errorData.detail || "Failed to load sales order lines.")
  }
  return response.json()
}

export async function allocateStockPacket(
  stockPacketId: number | string,
  payload: {
    sales_order_line_id: number
    quantity?: number
    reason?: string
  }
): Promise<FinishedStockPacket> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/stock/${stockPacketId}/allocate/`,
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
    const errorMsg =
      data.detail ||
      (data.sales_order_line_id && Array.isArray(data.sales_order_line_id)
        ? data.sales_order_line_id.join(" ")
        : null) ||
      (data.quantity && Array.isArray(data.quantity)
        ? data.quantity.join(" ")
        : null) ||
      (typeof data === "object" ? Object.values(data).flat().join(" ") : null) ||
      "Failed to allocate stock packet."
    throw new Error(errorMsg)
  }

  return data
}

export async function packReservedStockPacket(
  packetId: number | string,
  payload: {
    sales_order_line_id?: number
    quantity?: number
    reason?: string
  } = {}
): Promise<PacketDetail> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/packets/${packetId}/pack-reserved/`,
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
    const errorMsg =
      data.detail ||
      (data.sales_order_line_id && Array.isArray(data.sales_order_line_id)
        ? data.sales_order_line_id.join(" ")
        : null) ||
      (data.quantity && Array.isArray(data.quantity)
        ? data.quantity.join(" ")
        : null) ||
      (typeof data === "object" ? Object.values(data).flat().join(" ") : null) ||
      "Failed to pack reserved stock packet."
    throw new Error(errorMsg)
  }

  return data
}

export async function getStockMovements(): Promise<FinishedStockMovement[]> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/stock-movements/`)
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new Error(errorData.detail || "Failed to load stock movements.")
  }
  return response.json()
}
