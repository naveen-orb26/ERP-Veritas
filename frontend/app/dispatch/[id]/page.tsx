import { getDispatch } from "@/lib/api/dispatch-server"
import { getInvoicesServer } from "@/lib/api/invoicing-server"
import DispatchDetailView from "@/components/dispatch/dispatch-detail-view"
import { requireAuth } from "@/lib/auth/require-auth"
import { canSeePrices } from "@/lib/auth/roles"

export const dynamic = "force-dynamic"

export default async function DispatchDetailPage({
  params,
}: {
  params: Promise<{
    id: string
  }>
}) {
  const { id } = await params
  const user = await requireAuth()
  const canManageInvoices = canSeePrices(user.role)
  const dispatch = await getDispatch(id)
  // Backend filters by dispatch id (SalesInvoice.dispatch FK); manager+ only.
  const invoices = canManageInvoices
    ? await getInvoicesServer({ dispatch: dispatch.id })
    : []

  return (
    <DispatchDetailView
      dispatch={dispatch}
      initialInvoices={invoices}
      canManageInvoices={canManageInvoices}
    />
  )
}
