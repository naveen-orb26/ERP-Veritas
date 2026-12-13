"use client"
import type { BatchDetail } from "@/lib/api/production-types"

import Link from "next/link"
import { Package, ArrowRight, CheckCircle2, Clock } from "lucide-react"

type Props = {
  batch: BatchDetail
}

export default function PackingCard({ batch }: Props) {
  const packing = batch.packing || {
    exists: false,
    packet_count: 0,
    packed_quantity: 0,
    remaining_quantity: 0,
    can_generate: false,
  }

  const inspection = batch.inspection?.detail
  const acceptedQty = inspection?.accepted_quantity || 0
  const packedQty = packing.packed_quantity || 0
  const remainingQty = packing.remaining_quantity !== undefined 
    ? packing.remaining_quantity 
    : Math.max(acceptedQty - packedQty, 0)

  const isComplete = batch.status === "PACKING_COMPLETE" || (acceptedQty > 0 && remainingQty === 0 && packedQty > 0)
  const isInspectionDone = batch.status === "INSPECTION_COMPLETE" || batch.status === "PACKING_COMPLETE" || batch.status === "COMPLETED"

  if (!isInspectionDone && batch.status !== "PRODUCTION_COMPLETE") {
    return null
  }

  return (
    <div className="mt-6 rounded-xl border border-zinc-800 bg-zinc-900/40 p-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-purple-500/10 text-purple-400">
            <Package className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-xl font-semibold text-white">Packing & Packaging</h2>
            <p className="text-xs text-zinc-400">
              Discrete packet creation and allocation for dispatch
            </p>
          </div>
        </div>

        <span
          className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium border ${
            isComplete
              ? "border-green-500/30 bg-green-500/10 text-green-400"
              : packedQty > 0
              ? "border-yellow-500/30 bg-yellow-500/10 text-yellow-400"
              : "border-zinc-700 bg-zinc-800/60 text-zinc-400"
          }`}
        >
          {isComplete ? (
            <>
              <CheckCircle2 className="h-3.5 w-3.5" />
              Packing Complete
            </>
          ) : packedQty > 0 ? (
            <>
              <Clock className="h-3.5 w-3.5" />
              Partially Packed
            </>
          ) : (
            <>
              <Clock className="h-3.5 w-3.5" />
              Awaiting Packing
            </>
          )}
        </span>
      </div>

      <div className="mt-6 grid grid-cols-2 gap-4 sm:grid-cols-4">
        <div className="rounded-lg border border-zinc-800 bg-zinc-950/40 p-3">
          <p className="text-xs uppercase tracking-wide text-zinc-500">Accepted Qty</p>
          <p className="mt-1 text-lg font-bold text-white">{acceptedQty}</p>
        </div>
        <div className="rounded-lg border border-zinc-800 bg-zinc-950/40 p-3">
          <p className="text-xs uppercase tracking-wide text-zinc-500">Packed Qty</p>
          <p className="mt-1 text-lg font-bold text-purple-400">{packedQty}</p>
        </div>
        <div className="rounded-lg border border-zinc-800 bg-zinc-950/40 p-3">
          <p className="text-xs uppercase tracking-wide text-zinc-500">Remaining to Pack</p>
          <p className={`mt-1 text-lg font-bold ${remainingQty > 0 ? "text-yellow-400" : "text-green-400"}`}>
            {remainingQty}
          </p>
        </div>
        <div className="rounded-lg border border-zinc-800 bg-zinc-950/40 p-3">
          <p className="text-xs uppercase tracking-wide text-zinc-500">Total Packets</p>
          <p className="mt-1 text-lg font-bold text-white">{packing.packet_count || 0}</p>
        </div>
      </div>

      {acceptedQty > 0 && (
        <div className="mt-4">
          <div className="flex justify-between text-xs text-zinc-400 mb-1.5">
            <span>Packing Progress</span>
            <span>{Math.min(Math.round((packedQty / acceptedQty) * 100), 100)}%</span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-800">
            <div
              className={`h-full rounded-full transition-all ${isComplete ? "bg-green-500" : "bg-purple-500"}`}
              style={{ width: `${Math.min((packedQty / acceptedQty) * 100, 100)}%` }}
            />
          </div>
        </div>
      )}

      <div className="mt-6 flex flex-wrap items-center gap-3">
        {remainingQty > 0 && isInspectionDone && (
          <Link
            href={`/packing/packets/create?batch=${batch.id}`}
            className="inline-flex items-center gap-2 rounded-lg bg-purple-600 px-5 py-2.5 text-sm font-semibold text-white transition-all hover:bg-purple-500 hover:shadow-lg hover:shadow-purple-600/20"
          >
            <Package className="h-4 w-4" />
            Generate Packets ({remainingQty} units)
            <ArrowRight className="h-4 w-4" />
          </Link>
        )}

        <Link
          href={`/packing/packets?batch=${batch.id}`}
          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-800 px-4 py-2.5 text-sm font-medium text-zinc-300 transition-colors hover:bg-zinc-700 hover:text-white"
        >
          View All Packets
        </Link>

        {isComplete && (
          <Link
            href="/dispatch"
            className="inline-flex items-center gap-1.5 rounded-lg bg-green-600 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-green-500"
          >
            Go to Dispatch →
          </Link>
        )}
      </div>
    </div>
  )
}
