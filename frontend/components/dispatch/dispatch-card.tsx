import React from "react"
import Link from "next/link"
import StatusBadge from "@/components/common/status-badge"
import type { DispatchInfo } from "@/lib/api/dispatch-client"

interface Props {
  dispatch: DispatchInfo
}

export default function DispatchCard({ dispatch }: Props) {
  return (
    <Link href={`/dispatch/${dispatch.id}`} className="block">
      <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-5 transition hover:border-blue-600 hover:bg-zinc-900/40">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-3">
              <p className="text-lg font-semibold text-white">
                {dispatch.dispatch_number}
              </p>
              <StatusBadge status={dispatch.status} />
            </div>

            <p className="mt-1 text-sm text-zinc-400">
              Order: <span className="font-medium text-zinc-300">{dispatch.sales_order_number}</span>
            </p>
          </div>

          <div className="text-left sm:text-right">
            <p className="text-lg font-bold text-white">
              {Number(dispatch.total_quantity).toLocaleString()}{" "}
              <span className="text-xs font-normal text-zinc-400">pcs</span>
            </p>
            <p className="text-xs text-zinc-500">
              Date: {dispatch.dispatch_date}
            </p>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center justify-between border-t border-zinc-800/80 pt-3 text-xs text-zinc-400">
          <div>
            <span className="text-zinc-500">Customer: </span>
            <span className="text-zinc-300 font-medium">{dispatch.customer_name}</span>
          </div>

          {dispatch.delivery_partner && (
            <div>
              <span className="text-zinc-500">Carrier: </span>
              <span className="text-zinc-300">{dispatch.delivery_partner}</span>
              {dispatch.awb_number && (
                <span className="ml-1 text-zinc-400 font-mono">({dispatch.awb_number})</span>
              )}
            </div>
          )}
        </div>
      </div>
    </Link>
  )
}
