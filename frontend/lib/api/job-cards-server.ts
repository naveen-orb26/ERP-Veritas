import type { ProductionListSerializer } from "./generated-types"
import {
  authenticatedFetch,
} from "./server-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function
getJobCards(): Promise<ProductionListSerializer[]> {

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/production/`
    )

  if (!response.ok) {

    const errorText =
      await response.text()

    console.error(errorText)

    throw new Error(

      `Failed to fetch job cards: ${response.status}`
    )
  }

  return response.json()
}

export async function getJobCard(
  id: string
) {

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/production/${id}/`
    )

  if (!response.ok) {

    const errorText =
      await response.text()

    console.error(errorText)

    throw new Error(
      `Failed to fetch job card: ${response.status}`
    )
  }

  return response.json()
}

export async function
getProductionRequest(
  id: string
) {

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/production-requests/${id}/`
    )

  if (!response.ok) {

    const errorText =
      await response.text()

    console.error(errorText)

    throw new Error(

      `Failed to fetch production request: ${response.status}`
    )
  }

  return response.json()
}