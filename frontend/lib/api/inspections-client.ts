import {
  authenticatedBrowserFetch,
} from "./browser-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function
createInspection(
  payload: any
) {

  const response =
    await authenticatedBrowserFetch(

      `${API_BASE_URL}/api/inspections/`,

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

  const contentType = response.headers.get("content-type")
  let data: any

  if (contentType && contentType.includes("application/json")) {
    data = await response.json()
  } else {
    const text = await response.text()
    if (!response.ok) {
      throw new Error(`Server returned status ${response.status}: ${text.slice(0, 150)}`)
    }
    return { detail: text }
  }

  if (!response.ok) {
    throw new Error(JSON.stringify(data))
  }

  return data
}