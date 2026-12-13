import type { StockLedgerSerializer } from "./generated-types"
import { authenticatedFetch } from "@/lib/api/server-client"
import "server-only"

import { cookies }
from "next/headers"

const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL

export async function
getStockLedgerServer(): Promise<StockLedgerSerializer[]> {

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

      `${API_BASE_URL}/api/stock-ledger/`,

      {

        cache: "no-store",

        headers: {

          Cookie: cookieHeader,
        },
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch stock ledger"
    )
  }

  return response.json()
}