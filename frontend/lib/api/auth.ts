const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

// =====================================================
// LOGIN
// =====================================================

export async function loginUser(
  email: string,
  password: string,
) {

  const response = await fetch(
    `${API_BASE_URL}/api/auth/login/`,
    {
      method: "POST",

      credentials: "include",

      headers: {
        "Content-Type":
          "application/json",
      },

      body: JSON.stringify({
        email,
        password,
      }),
    }
  )

  const data =
    await response.json()

  if (!response.ok) {

    throw new Error(
      data.detail ||
      "Login failed."
    )
  }

  return data
}


// =====================================================
// CURRENT USER
// =====================================================

export async function getCurrentUser() {

  const response = await fetch(
    `${API_BASE_URL}/api/auth/me/`,
    {
      credentials: "include",

      cache: "no-store",
    }
  )

  if (!response.ok) {
    return null
  }

  return response.json()
}


// =====================================================
// LOGOUT
// =====================================================

export async function logoutUser() {

  const response = await fetch(
    `${API_BASE_URL}/api/auth/logout/`,
    {
      method: "POST",

      credentials: "include",
    }
  )

  if (!response.ok) {

    throw new Error(
      "Logout failed."
    )
  }

  return response.json()
}

