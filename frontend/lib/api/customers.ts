import type { CustomerListSerializer } from "./generated-types"
import { cookies } from "next/headers"

import { authenticatedFetch }
  from "./server-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

// =====================================================
// TYPES
// =====================================================

export interface Customer {

  id: number

  customer_code: string

  name: string
}

// =====================================================
// GET CUSTOMERS
// =====================================================

export async function getCustomers(): Promise<CustomerListSerializer[]> {

  const cookieStore =
    await cookies()

  const response =
    await authenticatedFetch(
      `${API_BASE_URL}/api/customers/`,
      {
        cache: "no-store",

        headers: {
          Cookie:
            cookieStore.toString(),
        },
      }
    )

  if (!response.ok) {

    const errorText =
      await response.text()

    console.error(errorText)

    throw new Error(
      `Failed to fetch customers: ${response.status}`
    )
  }

  return response.json()
}