const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// CREATE DEVELOPMENT SAMPLE
// =====================================================

export async function
createDevelopmentSample(
  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/development-samples/`,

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
      "Failed to create sample"
    )
  }

  return response.json()
}

// =====================================================
// UPDATE DEVELOPMENT SAMPLE
// =====================================================

export async function
updateDevelopmentSample(

  id: string | number,

  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/development-samples/${id}/`,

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
      "Failed to update sample"
    )
  }

  return response.json()
}

// =====================================================
// APPROVE SAMPLE
// =====================================================

  export async function
    approveDevelopmentSample(
      id: string
    ) {

      const response =
        await fetch(

          `${API_BASE_URL}/api/development-samples/${id}/approve/`,

          {

            method: "POST",

            credentials: "include",
          }
        )

      if (!response.ok) {

        const error =
        await response.json()

        const message =

          error.detail ||

          error.non_field_errors?.[0] ||

          error[0] ||

          "Failed to approve sample"

        throw new Error(message)
              }

      return response.json()
    }

// =====================================================
// REJECT SAMPLE
// =====================================================

export async function
rejectDevelopmentSample(
  id: string
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/development-samples/${id}/reject/`,

      {

        method: "POST",

        credentials: "include",
      }
    )

  if (!response.ok) {

    const error =
    await response.json()

    const message =

      error.detail ||

      error.non_field_errors?.[0] ||

      error[0] ||

      "Failed to approve sample"

    throw new Error(message)
  }

  return response.json()
}

