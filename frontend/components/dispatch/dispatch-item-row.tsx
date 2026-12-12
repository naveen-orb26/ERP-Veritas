import React from "react"
import type { DispatchItemInfo } from "@/lib/api/dispatch-client"

interface Props {
  item: DispatchItemInfo
}

export default function DispatchItemRow({ item }: Props) {
  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5 transition hover:border-zinc-700">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex items-center gap-3">
            <h4 className="text-base font-semibold text-white">
              {item.product_name || (item.product ? `Product #${item.product}` : `Line #${item.sales_order_line}`)}
            </h4>
            {item.sr_number && (
              <span className="rounded bg-zinc-800 px-2 py-0.5 text-xs text-zinc-300 font-mono">
                {item.sr_number}
              </span>
            )}
          </div>
          <p className="mt-1 text-xs text-zinc-400">
            Line #{item.sales_order_line}
          </p>
        </div>

        <div className="sm:text-right">
          <p className="text-xl font-bold text-white">
            {Number(item.dispatched_quantity).toLocaleString()}{" "}
            <span className="text-sm font-normal text-zinc-400">units</span>
          </p>
          <p className="text-xs text-zinc-500">Dispatched Quantity</p>
        </div>
      </div>

      {item.packets && item.packets.length > 0 && (
        <div className="mt-4 border-t border-zinc-800/80 pt-3">
          <p className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-400">
            Assigned Packets ({item.packets.length})
          </p>
          <div className="grid gap-2 sm:grid-cols-2 md:grid-cols-3">
            {item.packets.map((pkt) => (
              <div
                key={pkt.id}
                className="flex items-center justify-between rounded-lg border border-zinc-800 bg-zinc-950/80 px-3 py-2 text-xs"
              >
                <div>
                  <span className="font-mono font-medium text-blue-400">
                    {pkt.packet_number}
                  </span>
                  {pkt.batch_number && (
                    <span className="block text-[11px] text-zinc-500">
                      Batch: {pkt.batch_number}
                    </span>
                  )}
                </div>
                <div className="text-right">
                  <span className="font-semibold text-zinc-200">
                    {Number(pkt.quantity).toLocaleString()}
                  </span>
                  <span className="ml-1 text-[11px] text-zinc-500">qty</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
