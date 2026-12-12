import {
  authenticatedBrowserFetch,
} from "./browser-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function createBatch(
  data: {
    production: number
    planned_quantity: number
  }
) {

  const response =
    await authenticatedBrowserFetch(

      `${API_BASE_URL}/api/production-batches/`,

      {
        method: "POST",

        headers: {
          "Content-Type":
            "application/json",
        },

        body: JSON.stringify(data),
      }
    )

  if (!response.ok) {

    const error =
      await response.json()

    throw new Error(
      JSON.stringify(error)
    )
  }

  return response.json()
}