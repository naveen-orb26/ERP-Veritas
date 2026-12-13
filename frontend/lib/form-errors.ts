/** Field errors as DRF returns them ({field: ["message"]}) or as a form sets them. */
export type FieldErrors = Record<string, string | string[] | undefined>

/** First message for a field, or "". */
export function fieldError(errors: FieldErrors, field: string): string {
  const value = errors[field]
  return Array.isArray(value) ? value[0] ?? "" : value ?? ""
}
