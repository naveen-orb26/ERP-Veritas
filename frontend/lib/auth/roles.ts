// Role hierarchy (P2-A, approved 12 Dec 2026). Mirrors backend core/permissions.py.
// The backend enforces access; these helpers only shape the UI.
//   admin > board > manager > staff

export type Role = "staff" | "manager" | "board" | "admin"

export const ROLE_RANK: Record<Role, number> = {
  staff: 1,
  manager: 2,
  board: 3,
  admin: 4,
}

export const ROLE_LABELS: Record<Role, string> = {
  staff: "Staff",
  manager: "Manager",
  board: "Board",
  admin: "Admin",
}

export function roleRank(role: string | null | undefined): number {
  return ROLE_RANK[role as Role] ?? 0
}

export function hasRole(role: string | null | undefined, minimum: Role): boolean {
  return roleRank(role) >= ROLE_RANK[minimum]
}

/** Prices, amounts and invoice drafts: manager and above. */
export function canSeePrices(role: string | null | undefined): boolean {
  return hasRole(role, "manager")
}

/** Decisions: approvals, masters, orders, planning. Manager and above. */
export function canDecide(role: string | null | undefined): boolean {
  return hasRole(role, "manager")
}

/** Statistics, analytics and company performance: board and admin. */
export function canViewAnalytics(role: string | null | undefined): boolean {
  return hasRole(role, "board")
}

export function roleLabel(role: string | null | undefined): string {
  return ROLE_LABELS[role as Role] ?? (role || "Unknown")
}
