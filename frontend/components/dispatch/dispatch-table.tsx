import React from "react"
import DispatchCard from "./dispatch-card"
import type { DispatchInfo } from "@/lib/api/dispatch-client"

interface Props {
  dispatches: DispatchInfo[]
}

export default function DispatchTable({ dispatches }: Props) {
  if (!dispatches || dispatches.length === 0) {
    return (
      <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-12 text-center">
        <p className="text-zinc-400">No dispatches found.</p>
        <p className="mt-1 text-xs text-zinc-600">
          Create a dispatch from an approved sales order with packed stock.
        </p>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      {dispatches.map((dispatch) => (
        <DispatchCard key={dispatch.id} dispatch={dispatch} />
      ))}
    </div>
  )
}
