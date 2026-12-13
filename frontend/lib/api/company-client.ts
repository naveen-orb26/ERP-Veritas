import { authenticatedBrowserFetch } from "./browser-client"
import type { CompanyProfileChangeSerializer } from "./generated-types"
import { extractErrorMessage } from "./invoicing-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || ""

async function post(path: string, body?: unknown): Promise<CompanyProfileChangeSerializer> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body ?? {}),
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(extractErrorMessage(data) || "Request failed.")
  return data
}

/** Owner or admin proposes; the other role must approve. */
export function proposeCompanyChange(changes: Record<string, string | number>, reason: string) {
  return post("/api/company-profile/changes/", { ...changes, reason })
}

export function approveCompanyChange(id: number, note = "") {
  return post(`/api/company-profile/changes/${id}/approve/`, { note })
}

export function rejectCompanyChange(id: number, note = "") {
  return post(`/api/company-profile/changes/${id}/reject/`, { note })
}

export function cancelCompanyChange(id: number) {
  return post(`/api/company-profile/changes/${id}/cancel/`)
}
