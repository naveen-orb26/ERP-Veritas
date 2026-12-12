import { authenticatedBrowserFetch } from "./browser-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || ""

export interface StockReworkOperation {
  id: number
  rework_number: string
  source_packet: number
  source_packet_number: string
  source_product_name: string
  input_quantity: number
  target_product: number
  target_product_name: string
  destination_sales_order_line: number | null
  destination_order_number: string | null
  rework_job_card: number | null
  job_card_number: string | null
  loss_quantity: number
  output_quantity: number
  reinspection: number | null
  status: "INITIATED" | "IN_PROGRESS" | "REINSPECTION_PENDING" | "COMPLETED" | "CANCELLED" | string
  reason: string
  remarks: string
  created_by: number | null
  created_at: string
  updated_at: string
}

export interface CreateStockReworkRequest {
  source_packet_id: number
  input_quantity: number
  target_product_id?: number | null
  destination_sales_order_line_id?: number | null
  reason?: string
  remarks?: string
}

export interface RecordProcessLossRequest {
  loss_quantity: number
  reason?: string
  weight_kg?: number | string | null
}

export interface CompleteReworkQCRequest {
  accepted_quantity: number
  rejected_quantity: number
  remarks?: string
  units_per_packet?: number | null
}

export interface CancelReworkRequest {
  reason?: string
}

export interface ReworkLineageOperation {
  id: number
  rework_number: string
  status: string
  input_quantity: number
  loss_quantity: number
  output_quantity: number
  reason: string
  target_product_id: number
  target_product_name: string
  destination_sales_order_line_id: number | null
}

export interface ReworkLineageSourcePacket {
  id: number
  packet_number: string
  units_in_packet: number
  status: string
  reservation_status: string
  originating_sales_order_line_id: number | null
  originating_job_card_id: number | null
  originating_batch_id: number | null
  finished_stock_status: string | null
}

export interface ReworkLineageJobCard {
  id: number | null
  job_card_number: string | null
  is_rework: boolean | null
  status: string | null
  batch_id: number | null
  batch_number: string | null
  batch_actual_quantity: number | null
}

export interface ReworkLineageReinspection {
  id: number | null
  accepted_quantity: number | null
  rejected_quantity: number | null
  is_reinspection: boolean | null
}

export interface ReworkLineageOutputPacket {
  id: number
  packet_number: string
  units_in_packet: number
  status: string
  allocation_type: string
  reservation_status: string
  originating_sales_order_line_id: number | null
  originating_job_card_id: number | null
  originating_batch_id: number | null
}

export interface ReworkLineageScrapLog {
  id: number
  scrap_number: string
  quantity: number
  weight_kg: string | null
  reason: string
  inspection_id: number | null
}

export interface ReworkLineageMovement {
  id: number
  movement_type: string
  quantity: number
  packet_id: number
  remarks: string
  date: string
}

export interface StockReworkLineage {
  rework_operation: ReworkLineageOperation
  source_packet: ReworkLineageSourcePacket
  rework_job_card: ReworkLineageJobCard
  reinspection: ReworkLineageReinspection | null
  output_packets: ReworkLineageOutputPacket[]
  scrap_logs: ReworkLineageScrapLog[]
  movements: ReworkLineageMovement[]
}

export function getReworkStatusBadge(status: string) {
  switch (status) {
    case "INITIATED":
      return {
        label: "Initiated",
        badgeClass: "border-amber-500/30 bg-amber-500/10 text-amber-400",
        dotClass: "bg-amber-400",
        description: "Operation registered. Source packet allocated; awaiting shop-floor processing.",
      }
    case "IN_PROGRESS":
      return {
        label: "In Progress",
        badgeClass: "border-blue-500/30 bg-blue-500/10 text-blue-400",
        dotClass: "bg-blue-400",
        description: "Shop-floor batch execution underway.",
      }
    case "REINSPECTION_PENDING":
      return {
        label: "Pending Reinspection",
        badgeClass: "border-purple-500/30 bg-purple-500/10 text-purple-400",
        dotClass: "bg-purple-400",
        description: "Process loss recorded. Good output submitted for QC reinspection.",
      }
    case "COMPLETED":
      return {
        label: "Completed",
        badgeClass: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
        dotClass: "bg-emerald-400",
        description: "Reinspection complete. Output packets generated and source stock consumed.",
      }
    case "CANCELLED":
      return {
        label: "Cancelled",
        badgeClass: "border-rose-500/30 bg-rose-500/10 text-rose-400",
        dotClass: "bg-rose-400",
        description: "Rework cancelled. Source stock restored to shelf inventory.",
      }
    default:
      return {
        label: status || "Unknown",
        badgeClass: "border-zinc-700 bg-zinc-800 text-zinc-300",
        dotClass: "bg-zinc-400",
        description: `Status: ${status}`,
      }
  }
}

export async function getReworkOperations(): Promise<StockReworkOperation[]> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/stock-rework/`)
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new Error(errorData.detail || "Failed to load stock rework operations.")
  }
  const data = await response.json()
  return Array.isArray(data) ? data : data.results || []
}

export async function getReworkOperation(id: number | string): Promise<StockReworkOperation> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/stock-rework/${id}/`)
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new Error(errorData.detail || `Failed to load rework operation #${id}.`)
  }
  return response.json()
}

export async function getReworkLineage(id: number | string): Promise<StockReworkLineage> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/stock-rework/${id}/lineage/`)
  if (!response.ok) {
    const errorData = await response.json().catch(() => ({}))
    throw new Error(errorData.detail || `Failed to load lineage for rework operation #${id}.`)
  }
  return response.json()
}

export async function initiateStockRework(
  payload: CreateStockReworkRequest
): Promise<StockReworkOperation> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/stock-rework/`,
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
      (data.source_packet_id && Array.isArray(data.source_packet_id)
        ? data.source_packet_id.join(" ")
        : null) ||
      (data.input_quantity && Array.isArray(data.input_quantity)
        ? data.input_quantity.join(" ")
        : null) ||
      (typeof data === "object" ? Object.values(data).flat().join(" ") : null) ||
      "Failed to initiate rework operation."
    throw new Error(errorMsg)
  }

  return data
}

export async function recordProcessLoss(
  id: number | string,
  payload: RecordProcessLossRequest
): Promise<StockReworkOperation> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/stock-rework/${id}/record-loss/`,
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
      (data.loss_quantity && Array.isArray(data.loss_quantity)
        ? data.loss_quantity.join(" ")
        : null) ||
      (typeof data === "object" ? Object.values(data).flat().join(" ") : null) ||
      "Failed to record process loss."
    throw new Error(errorMsg)
  }

  return data
}

export async function completeReworkQC(
  id: number | string,
  payload: CompleteReworkQCRequest
): Promise<StockReworkOperation> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/stock-rework/${id}/complete-qc/`,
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
      (data.accepted_quantity && Array.isArray(data.accepted_quantity)
        ? data.accepted_quantity.join(" ")
        : null) ||
      (data.rejected_quantity && Array.isArray(data.rejected_quantity)
        ? data.rejected_quantity.join(" ")
        : null) ||
      (typeof data === "object" ? Object.values(data).flat().join(" ") : null) ||
      "Failed to complete rework QC reinspection."
    throw new Error(errorMsg)
  }

  return data
}

export async function cancelReworkOperation(
  id: number | string,
  payload: CancelReworkRequest = {}
): Promise<StockReworkOperation> {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/stock-rework/${id}/cancel/`,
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
      (typeof data === "object" ? Object.values(data).flat().join(" ") : null) ||
      "Failed to cancel rework operation."
    throw new Error(errorMsg)
  }

  return data
}
