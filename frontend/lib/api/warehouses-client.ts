const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// GET WAREHOUSES
// =====================================================

export async function
getWarehouses() {

  const response =
    await fetch(

      `${API_BASE_URL}/api/warehouses/`,

      {

        credentials: "include",

        cache: "no-store",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch warehouses"
    )
  }

  return response.json()
}