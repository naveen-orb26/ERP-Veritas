import type { MaterialSourceSerializer } from "./generated-types"
import { authenticatedFetch } from "@/lib/api/server-client"
import "server-only"

import { cookies }
from "next/headers"


const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// GET MATERIAL SOURCES
// =====================================================

export async function
getMaterialSourcesServer(): Promise<MaterialSourceSerializer[]> {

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

      `${API_BASE_URL}/api/material-sources/`,

      {

        cache: "no-store",

        headers: {

          Cookie: cookieHeader,
        },
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch material sources"
    )
  }

  return response.json()
}


// =====================================================
// GET MATERIAL SOURCE
// =====================================================

export async function
getMaterialSourceServer(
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
console.log(cookieHeader)
  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/material-sources/${id}/`,

      {

        cache: "no-store",

        headers: {

          Cookie: cookieHeader,
        },
      }
    )

console.log(response.status)

    if (!response.ok) {
    
    throw new Error(
      "Failed to fetch material source"
    )
  }

  return response.json()
}