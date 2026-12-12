const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function getDashboardOverview() {

  const response = await fetch(
    `${API_BASE_URL}/api/dashboard/overview/`,
    {
      cache: "no-store",

      credentials: "include",
    }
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