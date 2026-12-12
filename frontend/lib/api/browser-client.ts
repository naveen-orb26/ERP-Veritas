export async function
authenticatedBrowserFetch(
  endpoint: string,

  options: RequestInit = {}
) {

  return fetch(
    endpoint,
    {
      ...options,

      credentials: "include",
    }
  )
}