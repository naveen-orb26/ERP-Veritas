const API_BASE_URL =

  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// CREATE PURCHASE ORDER
// =====================================================

export async function
createPurchaseOrder(
  data: unknown
) {

  const response =

    await fetch(

      `${API_BASE_URL}/api/purchase-orders/`,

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

  const responseData =

    await response.json()

  if (!response.ok) {

    throw new Error(

      JSON.stringify(
        responseData
      )
    )
  }

  return responseData
}
// =====================================================
// UPDATE PURCHASE ORDER
// =====================================================

export async function
updatePurchaseOrder(

  id: string | number,

  data: unknown
) {

  const response =

    await fetch(

      `${API_BASE_URL}/api/purchase-orders/${id}/`,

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

  const responseData =

    await response.json()

  if (!response.ok) {

    throw new Error(

      JSON.stringify(
        responseData
      )
    )
  }

  return responseData
}
// =====================================================
// APPROVE PURCHASE ORDER
// =====================================================

export async function
approvePurchaseOrder(
  id: string
) {

  const response =

    await fetch(

      `${API_BASE_URL}/api/purchase-orders/${id}/approve/`,

      {

        method: "POST",

        credentials: "include",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to approve purchase order"
    )
  }

  return response.json()
}


// =====================================================
// CANCEL PURCHASE ORDER
// =====================================================

export async function
cancelPurchaseOrder(
  id: string
) {

  const response =

    await fetch(

      `${API_BASE_URL}/api/purchase-orders/${id}/cancel/`,

      {

        method: "POST",

        credentials: "include",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to cancel purchase order"
    )
  }

  return response.json()
}