"use client"
import type { SalesOrderOverviewLineSerializer } from "@/lib/api/generated-types"

import { errorMessage } from "@/lib/error-message"

import { useState } from "react"
import { resolveOrderSurplus } from "@/lib/api/sales"

interface SurplusDecisionCardProps {
  line: SalesOrderOverviewLineSerializer
  onResolved?: () => void
}

export default function SurplusDecisionCard({
  line,
  onResolved,
}: SurplusDecisionCardProps) {
  const [activeOption, setActiveOption] = useState<"A" | "B" | null>(null)
  const [customerRef, setCustomerRef] = useState("")
  const [excessPrice, setExcessPrice] = useState(line.unit_price || "")
  const [notes, setNotes] = useState("")
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)

  const isSurplusPending =
    line.surplus_pending_decision ||
    line.fulfilment_status === "SURPLUS_PENDING_DECISION" ||
    (line.commercial_surplus_quantity > 0 &&
      !line.has_pending_production &&
      line.fulfilment_status !== "APPROVED_EXCESS" &&
      line.fulfilment_status !== "SURPLUS_RETAINED_AS_STOCK")

  const surplusQty =
    line.unresolved_surplus_quantity ||
    line.commercial_surplus_quantity ||
    (line.cumulative_accepted_quantity ? Math.max(0, line.cumulative_accepted_quantity - line.quantity) : 0)

  if (!isSurplusPending && line.fulfilment_status !== "APPROVED_EXCESS" && line.fulfilment_status !== "SURPLUS_RETAINED_AS_STOCK") {
    return null
  }

  const handleOptionASubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!customerRef.trim()) {
      setError("Customer approval reference is required.")
      return
    }

    setLoading(true)
    setError(null)
    try {
      await resolveOrderSurplus(line.id, {
        decision: "APPROVE_EXCESS",
        customer_approval_ref: customerRef.trim(),
        agreed_excess_unit_price: excessPrice ? parseFloat(excessPrice) : undefined,
        customer_approval_notes: notes,
        approval_reason: "Customer accepted excess production",
      })
      setSuccess("Commercial excess approved successfully. Agreed fulfilment quantity updated.")
      setActiveOption(null)
      if (onResolved) onResolved()
      else window.location.reload()
    } catch (err) {
      setError(errorMessage(err) || "Failed to approve excess")
    } finally {
      setLoading(false)
    }
  }

  const handleOptionBSubmit = async () => {
    setLoading(true)
    setError(null)
    try {
      await resolveOrderSurplus(line.id, {
        decision: "RETAIN_AS_STOCK",
        notes: notes || "Customer declined excess; retained in finished stock",
        approval_reason: "Surplus retained as finished stock",
      })
      setSuccess("Commercial surplus retained as finished stock packets with full provenance.")
      setActiveOption(null)
      if (onResolved) onResolved()
      else window.location.reload()
    } catch (err) {
      setError(errorMessage(err) || "Failed to retain surplus as stock")
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="mt-4 rounded-xl border border-zinc-800 bg-zinc-950/70 p-4">
      {/* Status Badges for already resolved lines */}
      {line.fulfilment_status === "APPROVED_EXCESS" && (
        <div className="flex items-center justify-between text-xs text-emerald-400">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
            <span className="font-semibold uppercase tracking-wider">
              Customer Approved Excess Delivery
            </span>
          </div>
          <span className="text-zinc-400">
            Agreed Target:{" "}
            <strong className="text-white font-mono">
              {line.agreed_fulfilment_quantity}
            </strong>{" "}
            units (Ref: {line.customer_approval_ref || "Approved"})
          </span>
        </div>
      )}

      {line.fulfilment_status === "SURPLUS_RETAINED_AS_STOCK" && (
        <div className="flex items-center justify-between text-xs text-blue-400">
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 rounded-full bg-blue-500" />
            <span className="font-semibold uppercase tracking-wider">
              Surplus Retained as Finished Stock
            </span>
          </div>
          <span className="text-zinc-400">
            Order Allocation:{" "}
            <strong className="text-white font-mono">{line.quantity}</strong> units | Stock Surplus Packets Created
          </span>
        </div>
      )}

      {/* Action banner when surplus is pending a commercial decision */}
      {isSurplusPending && (
        <div>
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <span className="h-2 w-2 rounded-full bg-amber-500 animate-ping" />
                <span className="text-sm font-semibold text-amber-300">
                  Commercial Surplus Detected: +{surplusQty} units
                </span>
              </div>
              <p className="mt-1 text-xs text-zinc-400">
                Cumulative accepted production ({line.cumulative_accepted_quantity || (line.quantity + surplusQty)}) exceeds ordered requirement ({line.quantity}). Please record customer decision.
              </p>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => {
                  setActiveOption(activeOption === "A" ? null : "A")
                  setError(null)
                }}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  activeOption === "A"
                    ? "bg-emerald-600 text-white"
                    : "bg-emerald-950/70 border border-emerald-800 text-emerald-300 hover:bg-emerald-900"
                }`}
              >
                Option A: Customer Accepts Excess
              </button>
              <button
                type="button"
                onClick={() => {
                  setActiveOption(activeOption === "B" ? null : "B")
                  setError(null)
                }}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  activeOption === "B"
                    ? "bg-blue-600 text-white"
                    : "bg-blue-950/70 border border-blue-800 text-blue-300 hover:bg-blue-900"
                }`}
              >
                Option B: Retain as Stock
              </button>
            </div>
          </div>

          {/* Option A Form */}
          {activeOption === "A" && (
            <form onSubmit={handleOptionASubmit} className="mt-4 pt-3 border-t border-zinc-800 space-y-3">
              <p className="text-xs font-medium text-emerald-300">
                Option A: Customer accepts commercial excess. Agreed fulfilment target will update to include surplus ({line.quantity + surplusQty} units).
              </p>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs text-zinc-400 mb-1">
                    Customer PO Amendment / Approval Ref *
                  </label>
                  <input
                    type="text"
                    placeholder="e.g. AMEND-PO-2026-08 or Email Ref"
                    value={customerRef}
                    onChange={(e) => setCustomerRef(e.target.value)}
                    className="w-full rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-xs text-white focus:border-emerald-500 focus:outline-none"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs text-zinc-400 mb-1">
                    Agreed Excess Unit Price (₹)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    placeholder={`Default: ₹${line.unit_price}`}
                    value={excessPrice}
                    onChange={(e) => setExcessPrice(e.target.value)}
                    className="w-full rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-xs text-white focus:border-emerald-500 focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs text-zinc-400 mb-1">Approval Notes</label>
                <input
                  type="text"
                  placeholder="Optional notes or commercial conditions"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="w-full rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-xs text-white focus:border-emerald-500 focus:outline-none"
                />
              </div>

              {error && <p className="text-xs text-red-400">{error}</p>}

              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setActiveOption(null)}
                  className="rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-400 hover:bg-zinc-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={loading}
                  className="rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50 transition"
                >
                  {loading ? "Approving..." : `Confirm Customer Excess (${line.quantity + surplusQty} units)`}
                </button>
              </div>
            </form>
          )}

          {/* Option B Form */}
          {activeOption === "B" && (
            <div className="mt-4 pt-3 border-t border-zinc-800 space-y-3">
              <p className="text-xs font-medium text-blue-300">
                Option B: Customer declines excess. Original order quantity ({line.quantity}) is preserved.
                All {surplusQty} excess units will be packed as unreserved FIRST_QUALITY finished stock with full batch and order provenance.
              </p>

              <div>
                <label className="block text-xs text-zinc-400 mb-1">Audit Notes</label>
                <input
                  type="text"
                  placeholder="e.g. Customer requested strictly contracted quantity"
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="w-full rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-xs text-white focus:border-blue-500 focus:outline-none"
                />
              </div>

              {error && <p className="text-xs text-red-400">{error}</p>}

              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setActiveOption(null)}
                  className="rounded-lg border border-zinc-700 px-3 py-1.5 text-xs text-zinc-400 hover:bg-zinc-800"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={handleOptionBSubmit}
                  disabled={loading}
                  className="rounded-lg bg-blue-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50 transition"
                >
                  {loading ? "Processing..." : `Retain ${surplusQty} units as Stock`}
                </button>
              </div>
            </div>
          )}

          {success && (
            <p className="mt-2 text-xs text-emerald-400">{success}</p>
          )}
        </div>
      )}
    </div>
  )
}
