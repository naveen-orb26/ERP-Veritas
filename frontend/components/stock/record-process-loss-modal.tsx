"use client"

import { errorMessage } from "@/lib/error-message"

import React, { useState } from "react"
import {
  X,
  AlertCircle,
  CheckCircle2,
  SlidersHorizontal,
  Info,
  Scale,
} from "lucide-react"

import {
  StockReworkOperation,
  recordProcessLoss,
} from "@/lib/api/rework-client"

interface RecordProcessLossModalProps {
  isOpen: boolean
  onClose: () => void
  operation: StockReworkOperation
  onLossRecorded: () => void
}

export default function RecordProcessLossModal({
  isOpen,
  onClose,
  operation,
  onLossRecorded,
}: RecordProcessLossModalProps) {
  const [lossQuantity, setLossQuantity] = useState<number>(0)
  const [weightKg, setWeightKg] = useState<string>("")
  const [reason, setReason] = useState<string>("")
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState(false)

  if (!isOpen) return null

  const inputQty = operation.input_quantity || 0
  const calculatedOutput = Math.max(0, inputQty - (lossQuantity || 0))
  const isLossValid =
    !isNaN(lossQuantity) &&
    lossQuantity >= 0 &&
    lossQuantity <= inputQty

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isLossValid) {
      setError(`Process loss must be between 0 and ${inputQty} units.`)
      return
    }

    setSubmitting(true)
    setError(null)

    try {
      await recordProcessLoss(operation.id, {
        loss_quantity: Number(lossQuantity),
        reason: reason.trim() || undefined,
        weight_kg: weightKg.trim() ? Number(weightKg) : undefined,
      })

      setSuccess(true)
      setTimeout(() => {
        onLossRecorded()
        onClose()
      }, 1200)
    } catch (err) {
      setError(errorMessage(err) || "Failed to record process loss.")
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
          <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-400">
            <SlidersHorizontal className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">Record Process Loss</h2>
            <p className="text-xs text-zinc-400">
              Account for shop-floor loss before submitting output to QC reinspection.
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
              Process Loss Successfully Recorded
            </h3>
            <p className="text-xs text-zinc-400 max-w-sm mx-auto">
              Loss of <strong className="font-mono text-rose-400">{lossQuantity} units</strong> logged.
              Output quantity of <strong className="font-mono text-emerald-400">{calculatedOutput} units</strong> is now pending QC reinspection.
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

            {/* Context Summary */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-4 space-y-2 text-xs">
              <div className="flex justify-between items-center text-zinc-400">
                <span>Rework Operation</span>
                <span className="font-mono text-white font-semibold">
                  {operation.rework_number || `#${operation.id}`}
                </span>
              </div>
              <div className="flex justify-between items-center text-zinc-400">
                <span>Target Product</span>
                <span className="text-zinc-200 font-medium">
                  {operation.target_product_name || operation.source_product_name}
                </span>
              </div>
              <div className="flex justify-between items-center text-zinc-400 border-t border-zinc-800/80 pt-2">
                <span>Input Quantity</span>
                <span className="font-mono text-white font-bold text-sm">
                  {inputQty.toLocaleString()} units
                </span>
              </div>
            </div>

            {/* Loss Quantity Input */}
            <div>
              <label className="block text-xs font-semibold text-zinc-300 mb-1.5">
                Process Loss Quantity (Units) <span className="text-rose-400">*</span>
              </label>
              <input
                type="number"
                min={0}
                max={inputQty}
                value={lossQuantity}
                onChange={(e) => setLossQuantity(parseInt(e.target.value, 10) || 0)}
                required
                disabled={submitting}
                className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3.5 py-2 text-sm text-white placeholder-zinc-500 font-mono focus:border-amber-500 focus:outline-none transition disabled:opacity-50"
              />
              <p className="mt-1 text-[11px] text-zinc-500">
                Enter 0 if the batch was completed without any machining or shop-floor loss.
              </p>
            </div>

            {/* Calculated Remainder Output */}
            <div className="rounded-lg border border-zinc-800 bg-zinc-900/80 p-3 flex items-center justify-between text-xs">
              <span className="text-zinc-400 font-medium">Resulting QC Output:</span>
              <span className="font-mono font-bold text-emerald-400 text-sm">
                {calculatedOutput.toLocaleString()} units
              </span>
            </div>

            {/* Weight (kg) */}
            <div>
              <label className="block text-xs font-semibold text-zinc-300 mb-1.5 flex items-center gap-1.5">
                <Scale className="h-3.5 w-3.5 text-zinc-400" />
                Physical Loss Weight in kg (Optional)
              </label>
              <input
                type="number"
                step="0.001"
                min={0}
                value={weightKg}
                onChange={(e) => setWeightKg(e.target.value)}
                placeholder="e.g. 1.250"
                disabled={submitting}
                className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3.5 py-2 text-xs text-white placeholder-zinc-500 font-mono focus:border-amber-500 focus:outline-none transition disabled:opacity-50"
              />
            </div>

            {/* Reason */}
            <div>
              <label className="block text-xs font-semibold text-zinc-300 mb-1.5">
                Loss Reason / Scrap Notes
              </label>
              <textarea
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="e.g. Material shaved off during surface skimming..."
                rows={2}
                maxLength={255}
                disabled={submitting}
                className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3.5 py-2 text-xs text-white placeholder-zinc-500 focus:border-amber-500 focus:outline-none transition disabled:opacity-50"
              />
            </div>

            {/* Explanatory Notice */}
            <div className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-3 text-[11px] text-amber-300 flex items-start gap-2">
              <Info className="h-4 w-4 shrink-0 mt-0.5 text-amber-400" />
              <span>
                Process loss is recorded to ScrapLog with no inspection attached.
                Submitting updates the batch output to <strong>{calculatedOutput} units</strong> and moves the operation to <strong>REINSPECTION_PENDING</strong>.
              </span>
            </div>

            {/* Modal Actions */}
            <div className="flex items-center justify-end gap-3 pt-3 border-t border-zinc-800">
              <button
                type="button"
                onClick={onClose}
                disabled={submitting}
                className="rounded-lg border border-zinc-800 px-4 py-2 text-xs font-medium text-zinc-300 hover:bg-zinc-900 hover:text-white transition disabled:opacity-50"
              >
                Cancel
              </button>

              <button
                type="submit"
                disabled={submitting || !isLossValid}
                className="inline-flex items-center gap-2 rounded-lg bg-amber-600 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-500 transition active:scale-95 disabled:opacity-50"
              >
                {submitting ? "Recording..." : "Record Process Loss"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
