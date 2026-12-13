import type { RawMaterialListSerializer } from "./generated-types"
import { authenticatedFetch } from "@/lib/api/server-client"
import { cookies }
from "next/headers"

const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// GET RAW MATERIALS
// =====================================================

export async function
getRawMaterialsServer(): Promise<RawMaterialListSerializer[]> {

  const cookieStore =
    await cookies()

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/raw-materials/`,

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

      "Failed to fetch raw materials"
    )
  }

  return response.json()
}


// =====================================================
// GET SINGLE RAW MATERIAL
// =====================================================

export async function
getRawMaterial(
  id: string
) {

  const cookieStore =
    await cookies()

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/raw-materials/${id}/`,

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

      "Failed to fetch raw material"
    )
  }

  return response.json()
}