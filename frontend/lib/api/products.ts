import type { ProductListSerializer } from "./generated-types"
import { authenticatedFetch } from "@/lib/api/server-client"
import { cookies }
from "next/headers"

const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL

export async function
getProducts(): Promise<ProductListSerializer[]> {

  const cookieStore =
  await cookies()

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/products/`,

      {
        headers: {

          Cookie:
            cookieStore
              .toString(),
        },

        cache:
          "no-store",
      }
    )
  if (!response.ok) {

    throw new Error(
      "Failed to fetch products"
    )
  }


  
  return response.json()

  
}

export async function
getProduct(
  id: string
) {

  const cookieStore =
  await cookies()

  const response =
    await authenticatedFetch(

      `${API_BASE_URL}/api/products/${id}/`,

      {
        headers: {

          Cookie:
            cookieStore
              .toString(),
        },

        cache:
          "no-store",
      }
    )

  if (!response.ok) {
     

    console.log(API_BASE_URL)
     
    throw new Error(
      "Failed to fetch product"
    )
  }

  return response.json()
}