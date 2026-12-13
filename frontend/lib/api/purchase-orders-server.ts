import type { PurchaseOrderDetailSerializer, PurchaseOrderListSerializer } from "./generated-types"
import { authenticatedFetch } from "@/lib/api/server-client"
import "server-only"

import { cookies }
from "next/headers"


const API_BASE_URL =

  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// GET PURCHASE ORDERS
// =====================================================

export async function
getPurchaseOrdersServer(): Promise<PurchaseOrderListSerializer[]> {

  const cookieStore =

    await cookies()

  const cookieHeader =

    cookieStore
      .getAll()

      .map(
        (cookie) =>

          `${cookie.name}=${cookie.value}`
      )

      .join("; ")

  const response =

    await authenticatedFetch(

      `${API_BASE_URL}/api/purchase-orders/`,

      {

        cache: "no-store",

        headers: {

          Cookie: cookieHeader,
        },
      }
    )

  if (!response.ok) {

    throw new Error(

      "Failed to fetch purchase orders"
    )
  }

  return response.json()
}


// =====================================================
// GET PURCHASE ORDER
// =====================================================

export async function
getPurchaseOrderServer(
  id: string
): Promise<PurchaseOrderDetailSerializer> {

  const cookieStore =

    await cookies()

  const cookieHeader =

    cookieStore
      .getAll()

      .map(
        (cookie) =>

          `${cookie.name}=${cookie.value}`
      )

      .join("; ")

  const response =

    await authenticatedFetch(

      `${API_BASE_URL}/api/purchase-orders/${id}/`,

      {

        cache: "no-store",

        headers: {

          Cookie: cookieHeader,
        },
      }
    )

  if (!response.ok) {

    throw new Error(

      "Failed to fetch purchase order"
    )
  }

  return response.json()
}