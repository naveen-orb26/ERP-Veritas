import { authenticatedBrowserFetch }
  from "./browser-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function
createProductionRequest(
  data: {
    source_type: string
    sales_order_line?: number
    remarks?: string
  }
) {

  const response =
    await authenticatedBrowserFetch(
      `${API_BASE_URL}/api/production-requests/`,
      {
        method: "POST",

        headers: {
          "Content-Type":
            "application/json",
        },

        body: JSON.stringify(data),
      }
    )

  const result =
    await response.json()

  if (!response.ok) {

    throw new Error(

      result.detail ||

      JSON.stringify(result)
    )
  }

  return result
}

export async function
updateProductionRequest(
  id: number | string,

  data: Record<string, unknown>
) {

  const response =
    await authenticatedBrowserFetch(
      `${API_BASE_URL}/api/production-requests/${id}/`,
      {
        method: "PATCH",

        headers: {
          "Content-Type":
            "application/json",
        },

        body: JSON.stringify(data),
      }
    )

  const result =
    await response.json()

  if (!response.ok) {

    throw new Error(

      result.detail ||

      JSON.stringify(result)
    )
  }

  return result
}

export async function
deleteProductionRequest(
  id: number | string
) {

  const response =
    await authenticatedBrowserFetch(
      `${API_BASE_URL}/api/production-requests/${id}/`,
      {
        method: "DELETE",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to delete production request."
    )
  }
}

export async function
cancelProductionRequest(
  id:number|string
){

  const response=
    await fetch(

      `${API_BASE_URL}/api/production-requests/${id}/cancel/`,

      {

        method:"POST",

        credentials:"include",

      }

    )

  if(!response.ok){

    throw new Error(

      "Failed to cancel production request."

    )

  }

  return response.json()

}
