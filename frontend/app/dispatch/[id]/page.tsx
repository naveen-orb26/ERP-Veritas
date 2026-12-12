import {
  getDispatch,
  getInvoicesServer,
} from "@/lib/api/dispatch-server"
import DispatchDetailView from "@/components/dispatch/dispatch-detail-view"
import type { InvoiceInfo } from "@/lib/api/dispatch-client"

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
  const invoices: InvoiceInfo[] = await getInvoicesServer()

  // Match existing invoice for this exact dispatch.
  // Priority 1: Direct dispatch relationship if serialized.
  // Priority 2: Exact invoice number prefix match: INV-{dispatch_number}-{count:02d}
  // This ensures multiple dispatches of the same Sales Order never cross-display invoices.
  const matchingInvoice =
    invoices.find((inv) => {
      if (!inv) return false
      if ((inv as any).dispatch === dispatch.id || (inv as any).dispatch_id === dispatch.id) {
        return true
      }
      if (!inv.invoice_number || !dispatch.dispatch_number) return false
      const prefix = `INV-${dispatch.dispatch_number}-`
      return (
        inv.invoice_number === `INV-${dispatch.dispatch_number}` ||
        inv.invoice_number.startsWith(prefix)
      )
    }) || null

  return (
    <DispatchDetailView
      dispatch={dispatch}
      initialInvoice={matchingInvoice}
    />
  )
}
