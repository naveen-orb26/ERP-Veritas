import { authenticatedBrowserFetch } from "./browser-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || ""

// Matches alerts/serializers.py (AlertSerializer).
export interface AlertEntry {
  id: number
  kind: string
  kind_label: string
  severity: "WARNING" | "CRITICAL"
  status: "OPEN" | "RESOLVED"
  title: string
  message: string
  link: string
  data: Record<string, string>
  opened_at: string
  updated_at: string
  resolved_at: string | null
  resolved_by_email: string | null
  resolution: string
  events: { at: string; text: string }[]
}

export interface AlertSummary {
  open: number
  critical: number
  by_kind: Record<string, number>
  latest: AlertEntry[]
}

export async function getAlertSummary(): Promise<AlertSummary | null> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/alerts/summary/`, { cache: "no-store" })
  if (!response.ok) return null
  return response.json()
}
