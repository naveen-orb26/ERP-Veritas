import { requireRole } from "@/lib/auth/require-auth"

// Decisions and master data: manager and above (P2-A).
export default async function ManagerOnlyLayout({
  children,
}: {
  children: React.ReactNode
}) {
  await requireRole("manager")

  return <>{children}</>
}
