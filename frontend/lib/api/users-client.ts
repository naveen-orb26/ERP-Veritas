import { authenticatedBrowserFetch } from "./browser-client"
import type { UserSerializer } from "./generated-types"
import { extractErrorMessage } from "./invoicing-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || ""

export type Role = "admin" | "board" | "manager" | "staff"

async function send<T>(path: string, method: "POST" | "PATCH", body: unknown): Promise<T> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(extractErrorMessage(data) || "Request failed.")
  return data as T
}

export function createUser(payload: { email: string; full_name: string; role: Role; password: string }) {
  return send<UserSerializer>("/api/users/", "POST", payload)
}

export function updateUser(id: number, payload: Partial<{ full_name: string; role: Role; is_active: boolean }>) {
  return send<UserSerializer>(`/api/users/${id}/`, "PATCH", payload)
}

export function setUserPassword(id: number, password: string) {
  return send<{ detail: string }>(`/api/users/${id}/set-password/`, "POST", { password })
}

export function unlockUser(id: number) {
  return send<UserSerializer>(`/api/users/${id}/unlock/`, "POST", {})
}
