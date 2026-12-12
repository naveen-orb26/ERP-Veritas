import {
  authenticatedFetch,
} from "./server-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function
getInspections() {

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/inspections/`
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch inspections."
    )
  }

  return response.json()
}

export async function
getInspectionBatch(
  id: number
) {

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/production-batches/${id}/`
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch batch."
    )
  }

  return response.json()
}

export async function
getInspectionByBatch(
  batchId: string
) {

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/inspections/by-batch/?batch=${batchId}`
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch inspection."
    )
  }

  return response.json()
}