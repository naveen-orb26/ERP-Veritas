import type { GRNDetailSerializer, GRNListSerializer } from "./generated-types"
import { authenticatedFetch } from "@/lib/api/server-client"
import "server-only"

import { cookies }
from "next/headers"


const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// GET GRNS
// =====================================================

export async function
getGRNsServer(): Promise<GRNListSerializer[]> {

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

      `${API_BASE_URL}/api/grns/`,

      {

        cache: "no-store",

        headers: {

          Cookie: cookieHeader,
        },
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch GRNs"
    )
  }

  return response.json()
}


// =====================================================
// GET GRN
// =====================================================

export async function
getGRNServer(
  id: string
): Promise<GRNDetailSerializer> {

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

      `${API_BASE_URL}/api/grns/${id}/`,

      {

        cache: "no-store",

        headers: {

          Cookie: cookieHeader,
        },
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch GRN"
    )
  }

  return response.json()
}