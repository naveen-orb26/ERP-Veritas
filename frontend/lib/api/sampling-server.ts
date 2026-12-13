import type { DevelopmentSampleListSerializer } from "./generated-types"
import { authenticatedFetch } from "@/lib/api/server-client"
import { cookies }
from "next/headers"

const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// GET DEVELOPMENT SAMPLES
// =====================================================

export async function
getDevelopmentSamples(): Promise<DevelopmentSampleListSerializer[]> {

  const cookieStore =
    await cookies()

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/development-samples/`,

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
      "Failed to fetch samples"
    )
  }

  return response.json()
}
// =====================================================
// GET SINGLE SAMPLE
// =====================================================

export async function
getDevelopmentSample(
  id: string
) {

  const cookieStore =
    await cookies()

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/development-samples/${id}/`,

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
      "Failed to fetch sample"
    )
  }

  return response.json()
}
