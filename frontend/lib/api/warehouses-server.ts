import type { WarehouseSerializer } from "./generated-types"
import { authenticatedFetch } from "@/lib/api/server-client"
import "server-only"

import { cookies }
from "next/headers"


const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// GET WAREHOUSES
// =====================================================

export async function
getWarehousesServer(): Promise<WarehouseSerializer[]> {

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

      `${API_BASE_URL}/api/warehouses/`,

      {

        cache: "no-store",

        headers: {

          Cookie: cookieHeader,
        },
      }
    )
console.log(response.status)

  if (!response.ok) {
    const text =
    await response.text()

  console.log(text)
    throw new Error(
      "Failed to fetch warehouses"
    )
  }

  return response.json()
}