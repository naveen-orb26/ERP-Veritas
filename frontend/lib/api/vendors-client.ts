const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// CREATE VENDOR
// =====================================================

export async function
createVendor(
  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/vendors/`,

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

      "Failed to create vendor"
    )
  }

  return response.json()
}


// =====================================================
// UPDATE VENDOR
// =====================================================

export async function
updateVendor(

  id: string | number,

  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/vendors/${id}/`,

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

      "Failed to update vendor"
    )
  }

  return response.json()
}