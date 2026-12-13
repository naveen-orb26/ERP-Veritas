import { authenticatedFetch } from "@/lib/api/server-client"
import { cookies }
from "next/headers"

const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// GET RECIPE BY SAMPLE
// =====================================================

export async function
getRecipeBySampleServer(
  developmentSampleId: string
) {

  const cookieStore =
    await cookies()

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/recipes/?development_sample=${developmentSampleId}`,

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
      "Failed to fetch recipe"
    )
  }

  const data =
    await response.json()

  return data[0] || null
}