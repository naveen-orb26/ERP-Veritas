import {
  authenticatedBrowserFetch,
} from "./browser-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function
createJobCard(
  payload: unknown
) {

  const response =
    await authenticatedBrowserFetch(

      `${API_BASE_URL}/api/production/`,

      {
        method: "POST",

        headers: {
          "Content-Type":
            "application/json",
        },

        body: JSON.stringify(
          payload
        ),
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