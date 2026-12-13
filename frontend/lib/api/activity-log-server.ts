import { authenticatedFetch } from "@/lib/api/server-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

// Matches activity_log/serializers.py (ActivityLogSerializer).
export interface ActivityLogEntry {
  id: number
  timestamp: string
  action: string
  action_label: string
  module: string
  reference_id: string
  description: string
  ip_address: string | null
  user: number | null
  user_email: string | null
  user_role: string | null
}

export interface ActivityLogPage {
  count: number
  next: string | null
  previous: string | null
  results: ActivityLogEntry[]
}

export interface ActivityLogFacets {
  modules: string[]
  actions: { value: string; label: string }[]
  users: { id: number; email: string; role: string }[]
}

export interface ActivityLogQuery {
  module?: string
  action?: string
  user?: string
  reference_id?: string
  q?: string
  date_from?: string
  date_to?: string
  page?: string
  page_size?: string
}

// Server-only: the activity log is board/admin only (D5).
export async function getActivityLogs(query: ActivityLogQuery): Promise<ActivityLogPage> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query)) {
    if (value) params.set(key, value)
  }

  const response = await authenticatedFetch(
    `${API_BASE_URL}/api/activity-logs/?${params.toString()}`
  )

  // A page number past the end (e.g. after narrowing filters) is just empty.
  if (response.status === 404 && query.page && query.page !== "1") {
    return { count: 0, next: null, previous: null, results: [] }
  }

  if (!response.ok) {
    throw new Error(`Activity log fetch failed: ${response.status} ${await response.text()}`)
  }

  return response.json()
}

export async function getActivityLogFacets(): Promise<ActivityLogFacets> {
  const response = await authenticatedFetch(
    `${API_BASE_URL}/api/activity-logs/facets/`
  )

  if (!response.ok) {
    throw new Error(`Activity log facets fetch failed: ${response.status}`)
  }

  return response.json()
}
