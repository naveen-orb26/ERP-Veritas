"use client"

import { errorMessage } from "@/lib/error-message"

import React, { useState } from "react"
import {
  X,
  AlertCircle,
  CheckCircle2,
  ShieldCheck,
  Info,
  Package,
} from "lucide-react"

import {
  StockReworkOperation,
  completeReworkQC,
} from "@/lib/api/rework-client"

interface CompleteReworkQCModalProps {
  isOpen: boolean
  onClose: () => void
  operation: StockReworkOperation
  onQCCompleted: () => void
}

export default function CompleteReworkQCModal({
  isOpen,
  onClose,
  operation,
  onQCCompleted,
}: CompleteReworkQCModalProps) {
  const outputQty = operation.output_quantity || 0
  const inputQty = operation.input_quantity || 0
  const lossQty = operation.loss_quantity || 0

  const [acceptedQty, setAcceptedQty] = useState<number>(outputQty)
  const [rejectedQty, setRejectedQty] = useState<number>(0)
  const [unitsPerPacket, setUnitsPerPacket] = useState<string>("")
  const [remarks, setRemarks] = useState<string>("")
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState(false)

  if (!isOpen) return null

  const sumQC = (acceptedQty || 0) + (rejectedQty || 0)
  const isSumBalanced = sumQC === outputQty
  const isConservationBalanced = lossQty + (acceptedQty || 0) + (rejectedQty || 0) === inputQty

  const isFormValid =
    !isNaN(acceptedQty) &&
    acceptedQty >= 0 &&
    !isNaN(rejectedQty) &&
    rejectedQty >= 0 &&
    isSumBalanced &&
    isConservationBalanced

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!isFormValid) {
      setError(
        `Sum of accepted (${acceptedQty}) and rejected (${rejectedQty}) units must equal output quantity (${outputQty}).`
      )
      return
    }

    setSubmitting(true)
    setError(null)

    try {
      await completeReworkQC(operation.id, {
        accepted_quantity: Number(acceptedQty),
        rejected_quantity: Number(rejectedQty),
        remarks: remarks.trim() || undefined,
        units_per_packet: unitsPerPacket.trim() ? Number(unitsPerPacket) : undefined,
      })

      setSuccess(true)
      setTimeout(() => {
        onQCCompleted()
        onClose()
      }, 1200)
    } catch (err) {
      setError(errorMessage(err) || "Failed to complete rework QC reinspection.")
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
          <div className="p-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-white">Complete Rework QC Reinspection</h2>
            <p className="text-xs text-zinc-400">
              Submit reinspection results, resolve rejections to scrap, and generate output packets.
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
              Rework QC Completed & Reconciled
            </h3>
            <p className="text-xs text-zinc-400 max-w-sm mx-auto">
              Generated <strong className="font-mono text-emerald-400">{acceptedQty} accepted units</strong> into finished stock packets.
              {rejectedQty > 0 && (
                <> Resolved <strong className="font-mono text-rose-400">{rejectedQty} units</strong> to scrap.</>
              )}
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
                <span>Input / Process Loss</span>
                <span className="font-mono text-zinc-300">
                  {inputQty} input − {lossQty} loss
                </span>
              </div>
              <div className="flex justify-between items-center text-zinc-400 border-t border-zinc-800/80 pt-2">
                <span>Output Submitted for QC</span>
                <span className="font-mono text-emerald-400 font-bold text-sm">
                  {outputQty.toLocaleString()} units
                </span>
              </div>
            </div>

            {/* Accepted & Rejected Inputs Grid */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-emerald-400 mb-1.5">
                  Accepted Quantity <span className="text-rose-400">*</span>
                </label>
                <input
                  type="number"
                  min={0}
                  max={outputQty}
                  value={acceptedQty}
                  onChange={(e) => setAcceptedQty(parseInt(e.target.value, 10) || 0)}
                  required
                  disabled={submitting}
                  className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3.5 py-2 text-sm text-white font-mono focus:border-emerald-500 focus:outline-none transition disabled:opacity-50"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-rose-400 mb-1.5">
                  Rejected Quantity <span className="text-rose-400">*</span>
                </label>
                <input
                  type="number"
                  min={0}
                  max={outputQty}
                  value={rejectedQty}
                  onChange={(e) => setRejectedQty(parseInt(e.target.value, 10) || 0)}
                  required
                  disabled={submitting}
                  className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3.5 py-2 text-sm text-white font-mono focus:border-rose-500 focus:outline-none transition disabled:opacity-50"
                />
              </div>
            </div>

            {/* Live Conservation Balance Card */}
            <div
              className={`rounded-lg border p-3 text-xs space-y-1 transition ${
                isSumBalanced
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                  : "border-rose-500/40 bg-rose-500/10 text-rose-300"
              }`}
            >
              <div className="flex items-center justify-between font-semibold">
                <span>QC Accounting Balance:</span>
                <span>
                  {sumQC} / {outputQty} units
                </span>
              </div>
              <div className="text-[11px] font-mono opacity-80">
                Input ({inputQty}) = Loss ({lossQty}) + Accepted ({acceptedQty || 0}) + Rejected ({rejectedQty || 0})
              </div>
              {!isSumBalanced && (
                <p className="text-[11px] text-rose-400 font-medium pt-1">
                  Sum of accepted and rejected must equal {outputQty} units. Difference: {outputQty - sumQC}.
                </p>
              )}
            </div>

            {/* Packaging Size: units_per_packet */}
            <div>
              <label className="block text-xs font-semibold text-zinc-300 mb-1.5 flex items-center gap-1.5">
                <Package className="h-3.5 w-3.5 text-zinc-400" />
                Packaging Packet Size (Units / Packet)
              </label>
              <input
                type="number"
                min={1}
                value={unitsPerPacket}
                onChange={(e) => setUnitsPerPacket(e.target.value)}
                placeholder="Leave blank to use product default"
                disabled={submitting}
                className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3.5 py-2 text-xs text-white placeholder-zinc-500 font-mono focus:border-emerald-500 focus:outline-none transition disabled:opacity-50"
              />
              <p className="mt-1 text-[11px] text-zinc-500">
                Controls how accepted units will be split into finished stock packets.
              </p>
            </div>

            {/* Inspection Remarks */}
            <div>
              <label className="block text-xs font-semibold text-zinc-300 mb-1.5">
                QC Remarks / Audit Notes
              </label>
              <textarea
                value={remarks}
                onChange={(e) => setRemarks(e.target.value)}
                placeholder="QC inspection notes, quality observations..."
                rows={2}
                disabled={submitting}
                className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3.5 py-2 text-xs text-white placeholder-zinc-500 focus:border-emerald-500 focus:outline-none transition disabled:opacity-50"
              />
            </div>

            {/* Downstream Invariant Warning */}
            <div className="rounded-lg border border-emerald-500/20 bg-emerald-500/5 p-3 text-[11px] text-emerald-300 flex items-start gap-2">
              <Info className="h-4 w-4 shrink-0 mt-0.5 text-emerald-400" />
              <span>
                Rejections are resolved to SCRAP only (Phase 3B rule).
                Accepted units create new finished stock packets with original manufacturing provenance.
                Source stock is consumed atomically upon submission.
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
                disabled={submitting || !isFormValid}
                className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition active:scale-95 disabled:opacity-50"
              >
                {submitting ? "Completing QC..." : "Complete QC Reinspection"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
