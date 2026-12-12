import { cookies } from "next/headers"

import { redirect } from "next/navigation"

import { hasRole, type Role } from "@/lib/auth/roles"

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

export interface CurrentUser {
  id?: number
  email: string
  role: string
}

/**
 * Server-side gate for pages that need a minimum role. Users below it are
 * sent home with a notice; the backend still enforces every API call.
 */
export async function requireRole(minimum: Role): Promise<CurrentUser> {
  const user: CurrentUser = await requireAuth()

  if (!hasRole(user.role, minimum)) {
    redirect(`/?denied=${minimum}`)
  }

  return user
}
