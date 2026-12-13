import { AppShell } from "@/components/layout/app-shell"
import { CompanyProfileForm } from "@/components/settings/company-profile-form"
import { getCompanyProfile } from "@/lib/api/company-server"
import { requireAuth } from "@/lib/auth/require-auth"
import { hasRole } from "@/lib/auth/roles"

export const dynamic = "force-dynamic"

export default async function CompanySettingsPage() {
  const user = await requireAuth()
  const profile = await getCompanyProfile()
  const canEdit = hasRole(user.role, "admin")

  return (
    <AppShell user={user}>
      <div className="max-w-4xl space-y-6 p-8 text-white">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Company</h1>
          <p className="mt-1 text-sm text-zinc-400">
            The company master: GST state, GSTIN and default purchase order addresses are read from here.
            {canEdit ? "" : " Only an admin can change it."}
          </p>
        </div>
        <CompanyProfileForm profile={profile} canEdit={canEdit} />
      </div>
    </AppShell>
  )
}
