const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

// =====================================================
// CONFIRM SALES ORDER
// =====================================================

export async function
confirmSalesOrder(
  id: string
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/sales-orders/${id}/confirm/`,

      {
        method: "POST",

        credentials: "include",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to confirm order"
    )
  }
}

// =====================================================
// HOLD SALES ORDER
// =====================================================

export async function
holdSalesOrder(
  id: string
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/sales-orders/${id}/hold/`,

      {
        method: "POST",

        credentials: "include",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to place order on hold"
    )
  }
}


export async function
resumeSalesOrder(
  id: string
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/sales-orders/${id}/resume/`,

      {
        method: "POST",

        credentials: "include",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to resume order"
    )
  }
}


// =====================================================
// CANCEL SALES ORDER
// =====================================================

export async function
cancelSalesOrder(
  id: string
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/sales-orders/${id}/cancel/`,

      {
        method: "POST",

        credentials: "include",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to cancel order"
    )
  }
}