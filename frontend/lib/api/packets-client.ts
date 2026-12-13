import {
  authenticatedBrowserFetch,
} from "./browser-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function
generatePackets(
  payload: {
    inspection: number
    units_per_packet: number
  }
) {

  const response =
    await authenticatedBrowserFetch(

      `${API_BASE_URL}/api/packets/generate/`,

      {
        method: "POST",

        headers: {
          "Content-Type":
            "application/json",
        },

        body:
          JSON.stringify(
            payload
          ),
      }
    )

  const data =
    await response.json()

  if (!response.ok) {

    throw new Error(

      data.detail
      ||
      "Failed to generate packets."
    )
  }

  return data
}

export async function resolveRejection(
  inspectionId: number,
  payload: {
    /** Rejected units always go to scrap (Phase 3B); MOVE_TO_STOCK is historical only. */
    action: "SCRAP"
    quantity?: number
    weight_kg?: number | string | null
    reason?: string
    remarks?: string
  }
) {
  const response = await authenticatedBrowserFetch(
    `${API_BASE_URL}/api/inspections/${inspectionId}/resolve-rejection/`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    }
  )

  const data = await response.json()

  if (!response.ok) {
    throw new Error(
      data.detail || "Failed to resolve rejection."
    )
  }

  return data
}