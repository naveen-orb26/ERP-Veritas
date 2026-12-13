import "server-only"

import { authenticatedFetch } from "@/lib/api/server-client"
import type { AlertEntry } from "@/lib/api/alerts-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL

export interface AlertPage {
  count: number
  results: AlertEntry[]
}

export async function getAlerts(params: { status?: string; kind?: string; page?: string }): Promise<AlertPage> {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) if (value) query.set(key, value)
  const response = await authenticatedFetch(`${API_BASE_URL}/api/alerts/?${query.toString()}`)
  if (response.status === 404 && params.page && params.page !== "1") return { count: 0, results: [] }
  if (!response.ok) throw new Error(`Alerts fetch failed: ${response.status}`)
  return response.json()
}
