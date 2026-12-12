import Link from "next/link"
import { getDispatches } from "@/lib/api/dispatch-server"
import DispatchTable from "@/components/dispatch/dispatch-table"

export const dynamic = "force-dynamic"

export default async function DispatchPage() {
  const dispatches = await getDispatches()

  return (
    <div className="space-y-6 p-8 text-white">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-white">
            Dispatch Management
          </h1>
          <p className="mt-1 text-sm text-zinc-400">
            Track outbound shipments, confirm deliveries, and generate sales invoices.
          </p>
        </div>

        <Link
          href="/dispatch/create"
          className="inline-flex items-center justify-center rounded-lg bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-500"
        >
          + Create Dispatch
        </Link>
      </div>

      <DispatchTable dispatches={dispatches} />
    </div>
  )
}
