"use client"
import type { InspectionDetailSerializer } from "@/lib/api/generated-types"
import type { ReactNode } from "react"

import { errorMessage } from "@/lib/error-message"

import { useState } from "react"
import { useRouter } from "next/navigation"
import { resolveRejection } from "@/lib/api/packets-client"

function Metric({
  label,
  value,
  color = "text-white",
}: {
  label: string
  value: ReactNode
  color?: string
}) {
  return (
    <div className="flex items-center justify-between border-b border-zinc-800 py-3">
      <span className="text-sm text-zinc-400">{label}</span>
      <span className={`font-semibold ${color}`}>{value}</span>
    </div>
  )
}

type Props = {
  inspection: any
}

export default function InspectionResultsCard({ inspection }: Props) {
  const router = useRouter()

  const rejectedQty = inspection.rejected_quantity || 0
  const resolvedQty = inspection.resolved_rejected_quantity || 0
  const remainingRejectedQty = inspection.remaining_rejected_quantity !== undefined
    ? inspection.remaining_rejected_quantity
    : Math.max(rejectedQty - resolvedQty, 0)

  const [showResolutionForm, setShowResolutionForm] = useState(false)
  const [resolveQty, setResolveQty] = useState<number>(remainingRejectedQty || 1)
  const [weightKg, setWeightKg] = useState<string>("")
  const [reason, setReason] = useState("")
  const [remarks, setRemarks] = useState("")
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState("")
  const [success, setSuccess] = useState("")

  const handleResolve = async (e: React.FormEvent) => {
    e.preventDefault()
    setError("")
    setSuccess("")

    if (resolveQty <= 0) {
      setError("Resolution quantity must be greater than zero.")
      return
    }

    if (resolveQty > remainingRejectedQty) {
      setError(`Cannot resolve more than the remaining ${remainingRejectedQty} units.`)
      return
    }

    let parsedWeight: number | undefined = undefined
    if (weightKg.trim()) {
      parsedWeight = parseFloat(weightKg)
      if (isNaN(parsedWeight) || parsedWeight < 0) {
        setError("Weight must be a valid non-negative number.")
        return
      }
    }

    setLoading(true)
    try {
      await resolveRejection(inspection.id, {
        action: "SCRAP",
        quantity: resolveQty,
        weight_kg: parsedWeight,
        reason,
        remarks,
      })
      setSuccess(`Successfully logged ${resolveQty} units as scrap${parsedWeight !== undefined ? ` (${parsedWeight} kg)` : ""}.`)
      setShowResolutionForm(false)
      router.refresh()
    } catch (err) {
      setError(errorMessage(err) || "Failed to resolve rejection.")
    } finally {
      setLoading(false)
    }
  }

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "SCRAPPED":
        return <span className="rounded bg-red-950/80 px-2.5 py-0.5 text-xs font-medium text-red-300 border border-red-800">Scrapped</span>
      case "MOVED_TO_STOCK":
        return <span className="rounded bg-blue-950/80 px-2.5 py-0.5 text-xs font-medium text-blue-300 border border-blue-800">Moved to Stock (Seconds)</span>
      case "PARTIALLY_RESOLVED":
        return <span className="rounded bg-amber-950/80 px-2.5 py-0.5 text-xs font-medium text-amber-300 border border-amber-800">Partially Resolved</span>
      case "RESOLVED":
        return <span className="rounded bg-emerald-950/80 px-2.5 py-0.5 text-xs font-medium text-emerald-300 border border-emerald-800">Resolved</span>
      case "PENDING_DECISION":
        return <span className="rounded bg-yellow-950/80 px-2.5 py-0.5 text-xs font-medium text-yellow-300 border border-yellow-800">Pending Decision</span>
      default:
        return <span className="rounded bg-zinc-800 px-2.5 py-0.5 text-xs font-medium text-zinc-300">{status || "None"}</span>
    }
  }

  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-6 space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-xl font-semibold text-white">Inspection Results</h2>
        {rejectedQty > 0 && getStatusBadge(inspection.rejected_resolution)}
      </div>

      <div>
        <Metric label="Batch Quantity" value={inspection.batch_quantity} />
        <Metric label="Accepted Quantity" value={inspection.accepted_quantity} color="text-green-400" />
        <Metric label="Rejected Quantity" value={rejectedQty} color="text-red-400" />
        
        {rejectedQty > 0 && (
          <>
            <Metric label="Resolved Rejected" value={resolvedQty} color="text-blue-400" />
            <Metric
              label="Remaining Rejected"
              value={remainingRejectedQty}
              color={remainingRejectedQty > 0 ? "text-amber-400" : "text-zinc-500"}
            />
          </>
        )}

        <Metric label="Total Inspected" value={inspection.total_inspected} />
        <Metric label="Completion" value={`${inspection.completion_percentage}%`} color="text-blue-400" />
        <Metric label="Inspector" value={inspection.inspected_by || "-"} />
      </div>

      {/* Partial Rejection Resolution Action Controls */}
      {rejectedQty > 0 && remainingRejectedQty > 0 && inspection.id && (
        <div className="rounded-lg border border-red-900/60 bg-red-950/20 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-sm font-medium text-red-200">
                {remainingRejectedQty} Rejected Units Pending Resolution
              </p>
              <p className="text-xs text-zinc-400">
                All newly rejected units must be resolved directly as Scrap. Partial increments are supported.
              </p>
            </div>
            {!showResolutionForm && (
              <button
                onClick={() => {
                  setResolveQty(remainingRejectedQty)
                  setShowResolutionForm(true)
                }}
                className="rounded-lg bg-red-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-600 transition"
              >
                Log as Scrap
              </button>
            )}
          </div>

          {showResolutionForm && (
            <form onSubmit={handleResolve} className="mt-4 pt-3 border-t border-red-900/40 space-y-4">
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs text-zinc-400 mb-1">Action</label>
                  <div className="flex items-center h-9 px-3 rounded-lg border border-red-800 bg-red-950/50 text-xs font-medium text-red-300">
                    SCRAP (Direct)
                  </div>
                </div>
                <div>
                  <label className="block text-xs text-zinc-400 mb-1">
                    Quantity (Max {remainingRejectedQty})
                  </label>
                  <input
                    type="number"
                    min={1}
                    max={remainingRejectedQty}
                    value={resolveQty}
                    onChange={(e) => setResolveQty(parseInt(e.target.value) || 0)}
                    className="w-full rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-sm text-white focus:border-red-500 focus:outline-none"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs text-zinc-400 mb-1">
                    Weight in kg (Optional)
                  </label>
                  <input
                    type="number"
                    step="0.001"
                    min="0"
                    placeholder="e.g. 1.250"
                    value={weightKg}
                    onChange={(e) => setWeightKg(e.target.value)}
                    className="w-full rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-sm text-white focus:border-red-500 focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs text-zinc-400 mb-1">Reason / Defect Category</label>
                <input
                  type="text"
                  placeholder="e.g. Surface blemish, out of tolerance, cracking"
                  value={reason}
                  onChange={(e) => setReason(e.target.value)}
                  className="w-full rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-sm text-white focus:border-red-500 focus:outline-none"
                  required
                />
              </div>

              <div>
                <label className="block text-xs text-zinc-400 mb-1">Remarks</label>
                <input
                  type="text"
                  placeholder="Optional audit notes"
                  value={remarks}
                  onChange={(e) => setRemarks(e.target.value)}
                  className="w-full rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-sm text-white focus:border-red-500 focus:outline-none"
                />
              </div>

              {error && <p className="text-xs text-red-400">{error}</p>}

              <div className="flex items-center justify-end space-x-2 pt-2">
                <button
                  type="button"
                  onClick={() => setShowResolutionForm(false)}
                  className="rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-300 hover:bg-zinc-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="rounded-lg bg-red-700 px-4 py-1.5 text-xs font-semibold text-white hover:bg-red-600 disabled:opacity-50 transition"
                >
                  {loading ? "Processing..." : `Confirm Scrap (${resolveQty} units)`}
                </button>
              </div>
            </form>
          )}
        </div>
      )}

      {success && (
        <div className="rounded-lg bg-emerald-950/60 border border-emerald-800 p-3 text-xs text-emerald-300">
          {success}
        </div>
      )}

      {/* Resolution History Log */}
      {inspection.rejection_resolutions && inspection.rejection_resolutions.length > 0 && (
        <div className="pt-2">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-zinc-400">
            Rejection Resolution History
          </p>
          <div className="rounded-lg border border-zinc-800 overflow-hidden">
            <table className="w-full text-left text-xs text-zinc-300">
              <thead className="bg-zinc-950/70 text-zinc-400 border-b border-zinc-800">
                <tr>
                  <th className="px-3 py-2 font-medium">Action</th>
                  <th className="px-3 py-2 font-medium">Qty</th>
                  <th className="px-3 py-2 font-medium">Reference</th>
                  <th className="px-3 py-2 font-medium">Weight</th>
                  <th className="px-3 py-2 font-medium">Reason</th>
                  <th className="px-3 py-2 font-medium">Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800 bg-zinc-900/60">
                {inspection.rejection_resolutions.map((res: any) => (
                  <tr key={res.id}>
                    <td className="px-3 py-2">
                      {res.action === "SCRAP" ? (
                        <span className="text-red-400 font-medium">Scrapped</span>
                      ) : (
                        <span className="text-blue-400 font-medium">To Stock (Seconds - Historical)</span>
                      )}
                    </td>
                    <td className="px-3 py-2 font-semibold text-white">{res.quantity}</td>
                    <td className="px-3 py-2 text-zinc-400">
                      {res.packet_number ? (
                        <span className="font-mono text-blue-300">{res.packet_number}</span>
                      ) : res.scrap_number ? (
                        <span className="font-mono text-amber-400">{res.scrap_number}</span>
                      ) : res.scrap_log ? (
                        <span className="font-mono text-zinc-400">Scrap #{res.scrap_log}</span>
                      ) : (
                        "-"
                      )}
                    </td>
                    <td className="px-3 py-2 text-zinc-300">
                      {res.weight_kg ? `${res.weight_kg} kg` : "-"}
                    </td>
                    <td className="px-3 py-2 text-zinc-300 max-w-xs truncate">{res.reason || res.remarks || "-"}</td>
                    <td className="px-3 py-2 text-zinc-500 whitespace-nowrap">
                      {res.created_at ? new Date(res.created_at).toLocaleDateString() : "-"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div>
        <p className="mb-2 text-sm text-zinc-400">Remarks</p>
        <div className="min-h-16 rounded-lg border border-zinc-800 bg-zinc-950/40 p-4 text-sm text-zinc-300">
          {inspection.remarks || "-"}
        </div>
      </div>
    </div>
  )
}