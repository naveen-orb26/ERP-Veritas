import type { InspectionListSerializer } from "./generated-types"
import { authenticatedFetch } from "./server-client";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL;

export async function getInspections(): Promise<InspectionListSerializer[]> {

    const response =
        await authenticatedFetch(
            `${API_BASE_URL}/api/inspections/`
        );

    if (!response.ok) {

        throw new Error(
            "Failed to fetch inspections."
        );

    }

    return response.json();
}

export async function
getInspection(
  id: string
) {

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/inspections/${id}/`

    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch inspection."
    )

  }

  return response.json()

}

