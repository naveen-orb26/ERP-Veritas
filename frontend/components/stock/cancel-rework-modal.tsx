"use client"

import { errorMessage } from "@/lib/error-message"

import React, { useState } from "react"
import {
  X,
  AlertCircle,
  CheckCircle2,
  XCircle,
  AlertTriangle,
} from "lucide-react"

import {
  StockReworkOperation,
  cancelReworkOperation,
} from "@/lib/api/rework-client"

interface CancelReworkModalProps {
  isOpen: boolean
  onClose: () => void
  operation: StockReworkOperation
  onCancelled: () => void
}

export default function CancelReworkModal({
  isOpen,
  onClose,
  operation,
  onCancelled,
}: CancelReworkModalProps) {
  const [reason, setReason] = useState<string>("")
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState(false)

  if (!isOpen) return null

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setSubmitting(true)
    setError(null)

    try {
      await cancelReworkOperation(operation.id, {
        reason: reason.trim() || undefined,
      })

      setSuccess(true)
      setTimeout(() => {
        onCancelled()
        onClose()
      }, 1200)
    } catch (err) {
      setError(errorMessage(err) || "Failed to cancel rework operation.")
      setSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-sm animate-in fade-in duration-200">
      <div className="relative w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-950 p-6 text-white shadow-2xl">
        {/* Close Button */}
        <button
          onClick={onClose}
          disabled={submitting}
          className="absolute right-4 top-4 rounded-lg p-1 text-zinc-400 hover:bg-zinc-800 hover:text-white transition disabled:opacity-50"
        >
          <X className="h-5 w-5" />
        </button>

        {/* Modal Header */}
        <div className="flex items-center gap-3 border-b border-zinc-800/80 pb-4">
          <div className="p-2.5 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400">
            <XCircle className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">Cancel Rework Operation</h2>
            <p className="text-xs text-zinc-400">
              Release allocated source stock and terminate this rework operation.
            </p>
          </div>
        </div>

        {/* Success View */}
        {success ? (
          <div className="py-8 text-center space-y-3">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald-500/10 border border-emerald-500/30 text-emerald-400">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <h3 className="text-base font-semibold text-white">
              Rework Operation Cancelled
            </h3>
            <p className="text-xs text-zinc-400 max-w-sm mx-auto">
              Source packet stock has been released back to available inventory.
            </p>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-5 space-y-4">
            {/* Error Banner */}
            {error && (
              <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-3.5 text-xs text-red-400 flex items-start gap-2.5">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <span className="leading-relaxed">{error}</span>
              </div>
            )}

            {/* Irreversible Action Warning */}
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-300 flex items-start gap-3">
              <AlertTriangle className="h-5 w-5 shrink-0 text-rose-400 mt-0.5" />
              <div className="space-y-1">
                <h4 className="font-semibold text-rose-200">Confirmation Required</h4>
                <p className="opacity-90 leading-relaxed">
                  Cancelling will release the allocated source stock ({operation.input_quantity} units) back to
                  UNRESERVED shelf inventory. The rework Job Card and Batch will also be marked as CANCELLED.
                </p>
                <p className="text-[11px] text-zinc-400 pt-1">
                  Cancellation is only permitted while the operation is in INITIATED status and before any process loss or shop-floor execution has started.
                </p>
              </div>
            </div>

            {/* Context Summary */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-4 space-y-2 text-xs">
              <div className="flex justify-between items-center text-zinc-400">
                <span>Rework Operation</span>
                <span className="font-mono text-white font-semibold">
                  {operation.rework_number || `#${operation.id}`}
                </span>
              </div>
              <div className="flex justify-between items-center text-zinc-400">
                <span>Source Packet</span>
                <span className="font-mono text-zinc-300">
                  {operation.source_packet_number || `PKT #${operation.source_packet}`}
                </span>
              </div>
              <div className="flex justify-between items-center text-zinc-400">
                <span>Allocated Units to Release</span>
                <span className="font-mono text-white font-bold">
                  {operation.input_quantity?.toLocaleString()} units
                </span>
              </div>
            </div>

            {/* Reason Input */}
            <div>
              <label className="block text-xs font-semibold text-zinc-300 mb-1.5">
                Cancellation Reason <span className="text-rose-400">*</span>
              </label>
              <textarea
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Explain why this rework is being cancelled..."
                rows={3}
                required
                disabled={submitting}
                className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3.5 py-2 text-xs text-white placeholder-zinc-500 focus:border-rose-500 focus:outline-none transition disabled:opacity-50"
              />
            </div>

            {/* Modal Actions */}
            <div className="flex items-center justify-end gap-3 pt-3 border-t border-zinc-800">
              <button
                type="button"
                onClick={onClose}
                disabled={submitting}
                className="rounded-lg border border-zinc-800 px-4 py-2 text-xs font-medium text-zinc-300 hover:bg-zinc-900 hover:text-white transition disabled:opacity-50"
              >
                Keep Operation Active
              </button>

              <button
                type="submit"
                disabled={submitting || !reason.trim()}
                className="inline-flex items-center gap-2 rounded-lg bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-500 transition active:scale-95 disabled:opacity-50"
              >
                {submitting ? "Cancelling..." : "Confirm Cancellation"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
