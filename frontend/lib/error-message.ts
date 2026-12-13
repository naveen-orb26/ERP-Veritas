/**
 * Message of a caught value, or "" when it carries none, so callers can keep
 * their own fallback: `errorMessage(err) || "Could not save."`
 */
export function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message
  if (typeof error === "string") return error
  if (error && typeof error === "object" && "message" in error && typeof error.message === "string") {
    return error.message
  }
  return ""
}
