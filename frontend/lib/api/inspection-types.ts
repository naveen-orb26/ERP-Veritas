// Sections of GET /api/inspections/{id}/ (packing/serializers.py
// InspectionDetailSerializer). The detail response has no top-level id: use
// header.inspection_id.

import type {
  InspectionRejectionResolutionSerializer,
  PacketSerializer,
  ScrapLogSerializer,
} from "./generated-types"
import type { ProductFields } from "./production-types"

export interface InspectionHeader {
  inspection_id: number
  status: string
  status_display: string
  inspection_date: string
  batch_id: number
  batch_number: string
  job_card_id: number
  job_card_number: string
  production_request_id: number
  production_request_number: string | null
  sales_order_id: number | null
  sales_order_number: string | null
  customer_name: string | null
  remarks: string
}

export interface InspectionSummary {
  batch_quantity: number
  accepted_quantity: number
  rejected_quantity: number
  rejected_resolution: string
  rejected_resolution_display: string
  rejected_resolution_date: string | null
  rejected_resolution_notes: string
  resolved_rejected_quantity: number
  remaining_rejected_quantity: number
  shortage_quantity: number
  has_rejection_pending_decision: boolean
  rejection_resolutions: InspectionRejectionResolutionSerializer[]
  scrap_logs: ScrapLogSerializer[]
  total_inspected: number
  completion_percentage: number
  remarks: string
  inspected_by: string | null
}

export interface InspectionPacketSummary {
  total_packets: number
  accepted_packed_quantity: number
  packed_quantity: number
  remaining_to_pack: number
  packets: PacketSerializer[]
}

export interface InspectionWorkflow {
  batch_id: number
  status: string
  status_display: string
  can_create_packets: boolean
  remaining_to_pack: number
  has_shortage: boolean
  shortage_quantity: number
  can_resolve_rejection: boolean
  rejected_resolution: string
  next_action: "CREATE_PACKETS" | "VIEW_PACKETS"
}

export interface InspectionDetailData {
  header: InspectionHeader
  product: ProductFields & { id: number; colour?: string | null }
  inspection_summary: InspectionSummary
  packet_summary: InspectionPacketSummary
  workflow: InspectionWorkflow
  footer: { created_at: string; updated_at: string; created_by: string | null }
}

/** What the results card needs: the summary plus the inspection's id. */
export type InspectionResult = InspectionSummary & { id: number }

/** GET inspection prefill for a batch (InspectionPrefillSerializer). */
export interface InspectionPrefill {
  batch: { id: number; batch_number: string }
  job_card: { id: number; job_card_number: string }
  sales_order: { id: number | null; order_number: string | null }
  customer: { name: string | null }
  product: ProductFields & { id: number; mid_code?: string | null }
  production: {
    planned_quantity: number
    machine_name: string | null
    operator_name: string | null
    shift: string | null
    start_time: string | null
    end_time: string | null
  }
  inspection: { remaining_quantity: number }
  remaining_for_inspection: number
}
