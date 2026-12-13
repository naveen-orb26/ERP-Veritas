import "server-only"

import type { UserSerializer } from "./generated-types"
import { authenticatedFetch } from "./server-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL

/** All users (admin only). */
export async function getUsers(): Promise<UserSerializer[]> {
  const response = await authenticatedFetch(`${API_BASE_URL}/api/users/`)
  if (!response.ok) throw new Error(`Users fetch failed: ${response.status}`)
  const data = await response.json()
  return Array.isArray(data) ? data : data.results ?? []
}
