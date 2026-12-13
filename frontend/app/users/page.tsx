import { AppShell } from "@/components/layout/app-shell"
import { UsersManager } from "@/components/users/users-manager"
import { getUsers } from "@/lib/api/users-server"
import { requireRole } from "@/lib/auth/require-auth"

export const dynamic = "force-dynamic"

export default async function UsersPage() {
  // User management is admin only (D6).
  const user = await requireRole("admin")
  const users = await getUsers()

  return (
    <AppShell user={user}>
      <div className="space-y-6 p-8 text-white">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Users</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Sign-in accounts and their roles. Users are never deleted, only deactivated, so history keeps who did what. At
            least one active admin always remains, and company profile changes need an active owner (board) login as well.
          </p>
        </div>
        <UsersManager users={users} currentUserId={user.id} />
      </div>
    </AppShell>
  )
}
