import { cookies } from "next/headers"

import { redirect } from "next/navigation"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function requireAuth() {

  const cookieStore =
    await cookies()

  const accessToken =
    cookieStore.get("access_token")

  if (!accessToken) {

    redirect("/login")
  }

  const response = await fetch(
    `${API_BASE_URL}/api/auth/me/`,
    {
      cache: "no-store",

      headers: {
        Cookie:
          `access_token=${accessToken.value}`,
      },
    }
  )

  if (!response.ok) {

    redirect("/login")
  }

  return response.json()
}