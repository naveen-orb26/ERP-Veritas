import { AppShell } from "@/components/layout/app-shell"
import { CompanyChangeHistory, PendingCompanyChange } from "@/components/settings/company-change-card"
import { CompanyProfileForm } from "@/components/settings/company-profile-form"
import { getCompanyProfile, getCompanyProfileChanges } from "@/lib/api/company-server"
import { requireAuth } from "@/lib/auth/require-auth"

export const dynamic = "force-dynamic"

export default async function CompanySettingsPage() {
  const user = await requireAuth()
  // Owner (board) and admin together: one proposes, the other approves.
  const canPropose = user.role === "board" || user.role === "admin"
  const [profile, changes] = await Promise.all([
    getCompanyProfile(),
    canPropose ? getCompanyProfileChanges() : Promise.resolve([]),
  ])
  const pending = changes.find((change) => change.status === "PENDING")
  const history = changes.filter((change) => change.status !== "PENDING").slice(0, 10)

  return (
    <AppShell user={user}>
      <div className="max-w-4xl space-y-6 p-8 text-white">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Company</h1>
          <p className="mt-1 text-sm text-zinc-400">
            The company master: GST state, GSTIN, default purchase order addresses, payment reminder window and financial
            year are read from here. Changes need both the owner (board) and an admin: one submits, the other approves.
          </p>
        </div>
        {pending && user.id !== undefined && (
          <PendingCompanyChange change={pending} currentUserId={user.id} currentRole={user.role} />
        )}
        <CompanyProfileForm
          profile={profile}
          canPropose={canPropose}
          blockedReason={pending ? "A change is waiting for approval; new changes can be submitted after it is decided." : undefined}
        />
        {canPropose && <CompanyChangeHistory changes={history} />}
      </div>
    </AppShell>
  )
}
