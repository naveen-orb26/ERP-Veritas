// Shapes returned by backend/production/serializers.py for batch and job card
// screens. Only fields the frontend reads are declared.

export interface BatchStage {
  id: number
  stage_name: string
  status: string
  started_at: string | null
  completed_at: string | null
}

/** Order / job card identity shown on batch and job card screens. */
export interface OrderHeaderFields {
  sales_order_number?: string | null
  customer_name?: string | null
  production_request_number?: string | null
  job_card_number?: string | null
}

export interface ProductFields {
  image?: string | null
  product_name?: string | null
  sr_number?: string | null
  category?: string | null
  variant?: string | null
  color?: string | null
  /** Some serializers (inspection detail) spell it this way. */
  colour?: string | null
  base_unit?: string | null
  units_per_base_unit?: number | null
}

/** GET /api/production-batches/{id}/ (ProductionBatchDetailSerializer). */
export interface BatchDetail extends OrderHeaderFields, ProductFields {
  id: number
  batch_number: string
  status: string
  production: number
  planned_quantity: number
  actual_quantity: number | null
  /** Always a stage name or a phase label such as "Not Started". */
  current_stage: string
  stage_progress: { completed: number; total: number }
  stages: BatchStage[]
  machine_name: string | null
  operator_name: string | null
  shift: string | null
  start_time: string | null
  end_time: string | null
  is_frozen: boolean
  frozen_reason: string | null
  frozen_by: number | null
  frozen_at: string | null
  sales_order_id: number | null
  job_card_status?: string | null
  production_request_id?: number | null
  production_request_status?: string | null
  inspection: {
    exists: boolean
    can_create: boolean
    detail: {
      id: number
      status: string
      status_display: string
      accepted_quantity: number
      rejected_quantity: number | null
      total_inspected: number
      inspection_date: string
      packed_quantity: number
      remaining_to_pack: number
      remarks: string
      inspected_by: string | null
    } | null
  }
  packing: {
    exists: boolean
    packet_count: number
    packed_quantity: number
    remaining_quantity: number
    can_generate: boolean
  }
}

/** One row of the job card's batch_summary. */
export interface JobCardBatchSummary {
  id: number
  batch_number: string
  status: string
  current_stage: string
  stage_progress: { completed: number; total: number }
  planned_quantity: number
}

export interface JobCardHeader {
  job_card_number: string
  status: string
  sales_order_number: string | null
  production_request_number: string | null
  customer_name: string | null
  production_date: string | null
}

export interface JobCardFooter {
  created_at: string | null
  updated_at: string | null
  created_by: string | null
}

/** A value shown in a label/value row. */
export type DisplayValue = string | number | null | undefined
