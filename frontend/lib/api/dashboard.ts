import { authenticatedFetch } from "@/lib/api/server-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL

// Contracts mirror backend/dashboard/analytics.py. Decimals arrive as strings.
// Board/admin only (D5); server-side fetch carries the session cookie.

export type AnalyticsRange = "30d" | "90d" | "12m" | "fy"

export interface PeriodTotals {
  orders_value: string
  orders_units: number
  orders_count: number
  dispatched_units: number
  dispatch_count: number
  invoiced_value: string
  invoice_count: number
  accepted_units: number
  rejected_units: number
  rejection_rate: string | null
}

export interface SeriesPoint {
  bucket: string
  ordered_units: number
  dispatched_units: number
  accepted_units: number
  rejected_units: number
  invoiced_value: string | number
}

export interface BacklogLine {
  line: number
  sales_order: number
  order_number: string
  customer: string
  product: string
  target: number
  dispatched: number
  remaining: number
  remaining_value: string
  due_date: string | null
  days_late: number
}

export interface Snapshot {
  backlog: {
    lines: number
    units: number
    value: string
    late_lines: number
    late_units: number
    oldest: BacklogLine[]
  }
  finished_stock: { in_stock: number; reserved: number }
  receivables: { unpaid_total: string; unpaid_count: number; overdue_total: string; overdue_count: number }
  drafts_to_enter: number
  alerts: { low_stock: number; material_shortage: number; payment_overdue: number }
  production: {
    active_job_cards: number
    active_planned_units: number
    job_cards_by_status: Record<string, number>
    batches_by_status: Record<string, number>
  }
}

export interface DashboardAnalytics {
  period: {
    key: AnalyticsRange
    start: string
    end: string
    granularity: "day" | "week" | "month"
    label: string
    previous_start: string
    previous_end: string
    compare_label: string
  }
  totals: PeriodTotals
  previous: PeriodTotals
  series: SeriesPoint[]
  top_customers: {
    customer_id: number
    customer: string
    value: string
    units: number
    orders: number
    dispatched: number
  }[]
  top_products: {
    product_id: number
    sr_number: string
    name: string
    ordered_units: number
    ordered_value: string
    accepted: number
    rejected: number
    rejection_rate: string | null
  }[]
  stock_by_product: {
    product_id: number
    sr_number: string
    name: string
    in_stock: number
    reserved: number
    packets: number
  }[]
  snapshot: Snapshot
}

export async function getDashboardAnalytics(range: AnalyticsRange): Promise<DashboardAnalytics> {
  const response = await authenticatedFetch(`${API_BASE_URL}/api/dashboard/analytics/?range=${range}`)
  if (!response.ok) {
    throw new Error(`Dashboard fetch failed: ${response.status}`)
  }
  return response.json()
}

export interface ActivityItem {
  module: string
  action: string
  description: string
  timestamp: string
  reference_id: number | null
}

export async function getDashboardOverview(): Promise<{ snapshot: Snapshot; activity: ActivityItem[] }> {
  const response = await authenticatedFetch(`${API_BASE_URL}/api/dashboard/overview/`)
  if (!response.ok) {
    throw new Error(`Dashboard fetch failed: ${response.status}`)
  }
  return response.json()
}
