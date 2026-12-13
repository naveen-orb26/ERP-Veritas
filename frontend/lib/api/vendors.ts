import type { VendorSerializer } from "./generated-types"
import { authenticatedFetch } from "@/lib/api/server-client"
import { cookies }
from "next/headers"

const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// GET VENDORS
// =====================================================

export async function
getVendors(): Promise<VendorSerializer[]> {

  const cookieStore =
    await cookies()

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/vendors/`,

      {

        headers: {

          Cookie:
            cookieStore.toString(),
        },

        cache: "no-store",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch vendors"
    )
  }

  return response.json()
}


// =====================================================
// GET SINGLE VENDOR
// =====================================================

export async function
getVendor(
  id: string
) {

  const cookieStore =
    await cookies()

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/vendors/${id}/`,

      {

        headers: {

          Cookie:
            cookieStore.toString(),
        },

        cache: "no-store",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch vendor"
    )
  }

  return response.json()
}