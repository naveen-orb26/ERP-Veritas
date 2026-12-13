const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL

// =====================================================
// CREATE RAW MATERIAL
// =====================================================

export async function
createRawMaterial(
  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/raw-materials/`,

      {

        method: "POST",

        credentials: "include",

        headers: {

          "Content-Type":
            "application/json",
        },

        body: JSON.stringify(
          data
        ),
      }
    )

  if (!response.ok) {

    const error =
      await response.json()

    console.log(error)

    throw new Error(
      "Failed to create raw material"
    )
  }

  return response.json()
}


// =====================================================
// UPDATE RAW MATERIAL
// =====================================================

export async function
updateRawMaterial(

  id: string | number,

  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/raw-materials/${id}/`,

      {

        method: "PUT",

        credentials: "include",

        headers: {

          "Content-Type":
            "application/json",
        },

        body: JSON.stringify(
          data
        ),
      }
    )

  if (!response.ok) {

    const error =
      await response.json()

    console.log(error)

    throw new Error(
      "Failed to update raw material"
    )
  }

  return response.json()
}