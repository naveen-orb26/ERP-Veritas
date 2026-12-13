const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// GET MATERIAL SOURCES
// =====================================================

export async function
getMaterialSources() {

  const response =
    await fetch(

      `${API_BASE_URL}/api/material-sources/`,

      {
        credentials: "include",

        cache: "no-store",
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
getMaterialSource(
  id: string
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/material-sources/${id}/`,

      {
        credentials: "include",

        cache: "no-store",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch material source"
    )
  }

  return response.json()
}


// =====================================================
// CREATE MATERIAL SOURCE
// =====================================================

export async function
createMaterialSource(
  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/material-sources/`,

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

    throw new Error(

      error.detail ||

      error.non_field_errors?.[0] ||

      "Failed to create material source"
    )
  }

  return response.json()
}


// =====================================================
// UPDATE MATERIAL SOURCE
// =====================================================

export async function
updateMaterialSource(

  id: string | number,

  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/material-sources/${id}/`,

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

    throw new Error(

      error.detail ||

      error.non_field_errors?.[0] ||

      "Failed to update material source"
    )
  }

  return response.json()
}