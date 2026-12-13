const API_BASE_URL =
  process.env
    .NEXT_PUBLIC_API_BASE_URL


// =====================================================
// GET RECIPE BY SAMPLE
// =====================================================

export async function
getRecipeBySample(
  developmentSampleId: string
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/recipes/?development_sample=${developmentSampleId}`,

      {
        credentials: "include",
      }
    )

  if (!response.ok) {

    throw new Error(
      "Failed to fetch recipe"
    )
  }

  const data =
    await response.json()

  return data[0] || null
}
// =====================================================
// CREATE RECIPE
// =====================================================

export async function
createRecipe(
  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/recipes/`,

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
      "Failed to create recipe"
    )
  }

  return response.json()
}
// =====================================================
// UPDATE RECIPE
// =====================================================

export async function
updateRecipe(

  id: string | number,

  data: unknown
) {

  const response =
    await fetch(

      `${API_BASE_URL}/api/recipes/${id}/`,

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
      "Failed to update recipe"
    )
  }

  return response.json()
}