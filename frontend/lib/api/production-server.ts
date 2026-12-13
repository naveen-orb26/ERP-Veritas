import type { ProductionListSerializer, ProductionRequestSerializer } from "./generated-types"
import { authenticatedFetch }
  from "./server-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function
getProductionRequests(): Promise<ProductionRequestSerializer[]> {

  const response =
    await authenticatedFetch(
      `${API_BASE_URL}/api/production-requests/`
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch production requests."
    )
  }

  return response.json()
}

export async function
getProductionRequest(
  id: number | string
) {

  const response =
    await authenticatedFetch(
      `${API_BASE_URL}/api/production-requests/${id}/`
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch production request."
    )
  }

  return response.json()
}

export async function
getPendingSalesOrderLines() {

  const response =
    await authenticatedFetch(
      `${API_BASE_URL}/api/pending-sales-order-lines/`
    )

  if (!response.ok) {

    const errorText =
      await response.text()

    console.error(
      "Production requests API error:",
      response.status,
      errorText
    )

    throw new Error(
      `Failed to fetch production requests: ${response.status}`
    )
  }

  return response.json()
}

export async function
getJobCardsBySalesLine(
  salesOrderLine: string
): Promise<ProductionListSerializer[]> {

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/production/?sales_order_line=${salesOrderLine}`

    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch job cards."
    )

  }

  return response.json()

}
export async function
getJobCard(
  id:string
){

  const response=
    await authenticatedFetch(

      `${API_BASE_URL}/api/production/${id}/`

    )

  if(!response.ok){

    throw new Error(
      "Failed to fetch job card."
    )

  }

  return response.json()

}