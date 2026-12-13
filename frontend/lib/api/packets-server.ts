import type { PacketSerializer } from "./generated-types"
import {
  authenticatedFetch,
} from "./server-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function
getPackets(): Promise<PacketSerializer[]> {

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/packets/`
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch packets."
    )
  }

  return response.json()
}

export async function
getPacket(
  id: string
) {

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/packets/${id}/`
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch packet."
    )
  }

  return response.json()
}