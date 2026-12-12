import {
  authenticatedFetch,
} from "./server-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function getBatch(
  id: string
) {

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/production-batches/${id}/`,

      {
        cache: "no-store",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch batch."
    )
  }

  return response.json()
}