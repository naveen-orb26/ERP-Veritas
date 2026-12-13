const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL

export async function approveGRN(
  id: number
) {

  const response = await fetch(

    `${process.env.NEXT_PUBLIC_API_BASE_URL}/api/grns/${id}/approve/`,

    {

      method: "POST",

      credentials: "include",
    }
  )

  const data = await response.json().catch(() => ({}))

  if (!response.ok) {

    // Show the backend's reason (e.g. stock already used, PO quantity exceeded).
    throw new Error(
      typeof data?.detail === "string" ? data.detail : "Failed to approve GRN"
    )
  }

  return data
}


export async function cancelGRN(
  id: number
) {

  const response = await fetch(

    `${process.env.NEXT_PUBLIC_API_BASE_URL}/api/grns/${id}/cancel/`,

    {

      method: "POST",

      credentials: "include",
    }
  )

  const data = await response.json().catch(() => ({}))

  if (!response.ok) {

    // Show the backend's reason (e.g. stock already used, PO quantity exceeded).
    throw new Error(
      typeof data?.detail === "string" ? data.detail : "Failed to cancel GRN"
    )
  }

  return data
}

// =====================================================
// GET GRNS
// =====================================================

export async function
getGRNs() {

  const response =
    await fetch(

      `${API_BASE_URL}/api/grns/`,

      {

        credentials: "include",

        cache: "no-store",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch GRNs"
    )
  }

  return response.json()
}


// =====================================================
// GET GRN
// =====================================================

export async function
getGRN(
  id: string
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/grns/${id}/`,

      {

        credentials: "include",

        cache: "no-store",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch GRN"
    )
  }

  return response.json()
}


// =====================================================
// CREATE GRN
// =====================================================

export async function
createGRN(
  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/grns/`,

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

      "Failed to create GRN"
    )
  }

  return response.json()
}


// =====================================================
// UPDATE GRN
// =====================================================

export async function
updateGRN(

  id: string | number,

  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/grns/${id}/`,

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

      "Failed to update GRN"
    )
  }

  return response.json()
}