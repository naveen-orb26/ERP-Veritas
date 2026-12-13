import type { SalesOrderListSerializer } from "./generated-types"
import { authenticatedFetch } from "@/lib/api/server-client"
import { cookies }
from "next/headers"

const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL

// =====================================================
// GET SALES ORDERS
// =====================================================

export async function
getSalesOrders(): Promise<SalesOrderListSerializer[]> {

  const cookieStore =
    await cookies()

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/sales-orders/`,

      {

        headers: {

          Cookie:
            cookieStore
              .toString(),
        },

        cache:
          "no-store",
      }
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

// =====================================================
// GET SINGLE SALES ORDER
// =====================================================

export async function
getSalesOrder(
  id: string
) {

  const cookieStore =
    await cookies()

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/sales-orders/${id}/`,

      {

        headers: {

          Cookie:
            cookieStore
              .toString(),
        },

        cache:
          "no-store",
      }
    )

  if (!response.ok) {

    const errorText =
      await response.text()

    console.log(errorText)

    throw new Error(
      errorText
    )
  }

  return response.json()
}

// =====================================================
// DISPATCH PREVIEW
// =====================================================

export async function
getDispatchPreview(
  id: string
) {

  const cookieStore =
    await cookies()

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/sales-orders/${id}/dispatch-preview/`,

      {

        headers: {

          Cookie:
            cookieStore
              .toString(),
        },

        cache:
          "no-store",
      }
    )

  if (!response.ok) {

    const errorText =
      await response.text()

    console.log(errorText)

    throw new Error(
      errorText
    )
  }

  return response.json()
}

// =====================================================
// SALES ORDER OVERVIEW
// =====================================================

export async function
getSalesOrderOverview(
  id: string
) {

  const cookieStore =
    await cookies()

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/sales-orders/${id}/overview/`,

      {

        headers: {

          Cookie:
            cookieStore
              .toString(),
        },

        cache:
          "no-store",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch sales order overview."
    )
  }

  return response.json()
}