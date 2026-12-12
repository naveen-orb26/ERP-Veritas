/**
 * Formats a money value for display. Returns "—" when the value is absent,
 * which is how the API hides prices from roles that may not see them (P2-A).
 */
export function formatMoney(value: unknown): string {
  if (value === undefined || value === null || value === "") {
    return "—"
  }
  const amount = Number(value)
  if (!Number.isFinite(amount)) {
    return "—"
  }
  return `₹${amount.toLocaleString("en-IN", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}
