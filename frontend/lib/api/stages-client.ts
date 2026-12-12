import {
  authenticatedBrowserFetch,
} from "./browser-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function startStage(
  batchId: number
) {

  const response =
    await authenticatedBrowserFetch(

      `${API_BASE_URL}/api/production-batches/${batchId}/start-stage/`,

      {
        method: "POST",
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

export async function completeStage(
  batchId: number
) {

  const response =
    await authenticatedBrowserFetch(

      `${API_BASE_URL}/api/production-batches/${batchId}/complete-stage/`,

      {
        method: "POST",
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