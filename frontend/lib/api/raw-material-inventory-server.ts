import type { RawMaterialInventorySerializer } from "./generated-types"
import { authenticatedFetch } from "@/lib/api/server-client"

import "server-only"

import { cookies }
from "next/headers"


const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// GET INVENTORY LIST
// =====================================================

export async function
getRawMaterialInventoryServer(): Promise<RawMaterialInventorySerializer[]> {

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

      `${API_BASE_URL}/api/raw-material-inventory/`,

      {

        cache: "no-store",

        headers: {

          Cookie: cookieHeader,
        },
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch inventory"
    )
  }

  return response.json()
}


// =====================================================
// GET INVENTORY DETAIL
// =====================================================

export async function
getRawMaterialInventoryDetailServer(
  id: string
) {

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

      `${API_BASE_URL}/api/raw-material-inventory/${id}/`,

      {

        cache: "no-store",

        headers: {

          Cookie: cookieHeader,
        },
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch inventory detail"
    )
  }

  return response.json()
}