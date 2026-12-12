import { getDispatch } from "@/lib/api/dispatch-server"
import { getInvoicesServer } from "@/lib/api/invoicing-server"
import DispatchDetailView from "@/components/dispatch/dispatch-detail-view"

export const dynamic = "force-dynamic"

export default async function DispatchDetailPage({
  params,
}: {
  params: Promise<{
    id: string
  }>
}) {
  const { id } = await params
  const dispatch = await getDispatch(id)
  // Backend filters by dispatch id (SalesInvoice.dispatch FK)
  const invoices = await getInvoicesServer({ dispatch: dispatch.id })

  return (
    <DispatchDetailView
      dispatch={dispatch}
      initialInvoices={invoices}
    />
  )
}
