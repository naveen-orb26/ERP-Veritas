import { authenticatedFetch } from "@/lib/api/server-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

// Server-only: analytics are board/admin only (P2-A), so the request must
// carry the user's session cookie.
export async function getDashboardOverview() {

  const response = await authenticatedFetch(
    `${API_BASE_URL}/api/dashboard/overview/`
  )

  if (!response.ok) {

    const errorText =
      await response.text()

    console.error(errorText)

    throw new Error(
      `Dashboard fetch failed: ${response.status}`
    )
  }

  return response.json()
}
