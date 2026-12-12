import { cookies } from "next/headers"
import { redirect } from "next/navigation"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export async function authenticatedFetch(
  endpoint: string,
  options: RequestInit = {}
) {
  const cookieStore = await cookies()
  const accessToken = cookieStore.get("access_token")?.value

  const response = await fetch(
    endpoint,
    {
      ...options,
      headers: {
        ...(options.headers || {}),
        Cookie: `access_token=${accessToken}`,
      },
      cache: "no-store",
    }
  )

  if (response.status === 401) {
    redirect("/login")
  }

  return response
}