"use client"

import { errorMessage } from "@/lib/error-message"

import React, { useEffect, useState, useMemo } from "react"
import {
  X,
  Wrench,
  AlertCircle,
  CheckCircle2,
  Factory,
  Loader2,
  Info,
  AlertTriangle,
  Boxes,
} from "lucide-react"

import {
  FinishedStockPacket,
  PacketDetail,
  SalesOrderLineSummary,
  getPacketDetail,
  getSalesOrderLines,
} from "@/lib/api/stock-client"
import {
  StockReworkOperation,
  initiateStockRework,
} from "@/lib/api/rework-client"

interface StockReworkInitiationModalProps {
  isOpen: boolean
  onClose: () => void
  stockPacket: FinishedStockPacket
  initialPacketDetail?: PacketDetail | null
  onReworkInitiated?: (result: StockReworkOperation) => void
}

export default function StockReworkInitiationModal({
  isOpen,
  onClose,
  stockPacket,
  initialPacketDetail,
  onReworkInitiated,
}: StockReworkInitiationModalProps) {
  const [packetDetail, setPacketDetail] = useState<PacketDetail | null>(
    initialPacketDetail || null
  )
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [orderLines, setOrderLines] = useState<SalesOrderLineSummary[]>([])
  const [loadingLines, setLoadingLines] = useState(false)

  // Rework parameters
  const [isPartial, setIsPartial] = useState(false)
  const [inputQty, setInputQty] = useState<string>(
    stockPacket.quantity ? String(stockPacket.quantity) : "1"
  )
  const [selectedLineId, setSelectedLineId] = useState<string>("")
  const [reason, setReason] = useState("")
  const [remarks, setRemarks] = useState("")

  // Submission state
  const [submitting, setSubmitting] = useState(false)
  const [submissionError, setSubmissionError] = useState<string | null>(null)
  const [successResult, setSuccessResult] = useState<StockReworkOperation | null>(null)

  // 1. Fetch fresh physical Packet details
  useEffect(() => {
    // Deferred so no state is set synchronously in the effect; cancelled if deps change.
    const timer = setTimeout(() => {
      if (!isOpen || !stockPacket) return
  
      setSubmissionError(null)
      setSuccessResult(null)
      setIsPartial(false)
      setInputQty(stockPacket.quantity ? String(stockPacket.quantity) : "1")
      setSelectedLineId("")
      setReason("")
      setRemarks("")
  
      if (initialPacketDetail) {
        setPacketDetail(initialPacketDetail)
        setLoadingDetail(false)
      } else {
        setLoadingDetail(true)
        getPacketDetail(stockPacket.packet)
          .then((detail) => {
            setPacketDetail(detail)
          })
          .catch((err) => {
            console.error("Failed to load packet detail:", err)
          })
          .finally(() => setLoadingDetail(false))
      }
      }, 0)
    return () => clearTimeout(timer)
  }, [isOpen, stockPacket, initialPacketDetail])

  // 2. Fetch destination order lines for optional destination assignment
  useEffect(() => {
    // Deferred so no state is set synchronously in the effect; cancelled if deps change.
    const timer = setTimeout(() => {
      if (!isOpen) return
  
      setLoadingLines(true)
      getSalesOrderLines()
        .then((data) => setOrderLines(Array.isArray(data) ? data : []))
        .catch((err) => {
          console.error("Failed to load sales order lines:", err)
        })
        .finally(() => setLoadingLines(false))
      }, 0)
    return () => clearTimeout(timer)
  }, [isOpen])

  // Target product ID from packet
  const targetProductId = packetDetail?.product

  // Compatible destination lines strictly filtered by matching Product ID
  const compatibleLines = useMemo(() => {
    if (!targetProductId) return []

    return orderLines.filter((line) => {
      if (line.product !== targetProductId) return false
      if (["FULFILLED", "CANCELLED"].includes(line.fulfilment_status)) return false
      return true
    })
  }, [orderLines, targetProductId])

  const selectedLine = useMemo(() => {
    if (!selectedLineId) return null
    return compatibleLines.find((l) => l.id === Number(selectedLineId)) || null
  }, [compatibleLines, selectedLineId])

  // Quantities
  const availableQty = stockPacket.quantity || packetDetail?.units_in_packet || 0
  const effectiveInputQty = isPartial ? Number(inputQty) : availableQty

  // Eligibility evaluation
  const eligibilityError = useMemo(() => {
    if (loadingDetail) return null
    if (!packetDetail) {
      return "Unable to verify physical packet details."
    }
    if (stockPacket.status !== "IN_STOCK") {
      return `FinishedStockPacket status is '${stockPacket.status}'. Only 'IN_STOCK' items can enter rework.`
    }
    if (packetDetail.status !== "AVAILABLE") {
      return `Physical Packet status is '${packetDetail.status}'. Only 'AVAILABLE' packets can enter rework.`
    }
    if (packetDetail.allocation_type !== "STOCK") {
      return `Packet allocation_type is '${packetDetail.allocation_type}'. Only 'STOCK' allocation packets can enter rework.`
    }
    if (packetDetail.reservation_status !== "UNRESERVED") {
      return `Physical Packet reservation_status is '${packetDetail.reservation_status}'. Only 'UNRESERVED' packets can enter rework.`
    }
    if (availableQty <= 0) {
      return "Packet has zero available units."
    }
    return null
  }, [loadingDetail, packetDetail, stockPacket.status, availableQty])

  // Form input validation
  const validationError = useMemo(() => {
    if (eligibilityError) return eligibilityError
    if (!effectiveInputQty || effectiveInputQty <= 0) {
      return "Rework input quantity must be greater than zero."
    }
    if (effectiveInputQty > availableQty) {
      return `Rework input quantity (${effectiveInputQty}) cannot exceed available stock (${availableQty}).`
    }
    if (isPartial && effectiveInputQty >= availableQty) {
      return `For partial rework, input quantity must be strictly less than available stock (${availableQty}). Select full rework instead.`
    }
    return null
  }, [eligibilityError, effectiveInputQty, availableQty, isPartial])

  // Handle Submit
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (validationError || submitting || !packetDetail) return

    setSubmitting(true)
    setSubmissionError(null)

    try {
      // Must submit physical Packet ID
      const result = await initiateStockRework({
        source_packet_id: packetDetail.id,
        input_quantity: effectiveInputQty,
        destination_sales_order_line_id: selectedLineId ? Number(selectedLineId) : undefined,
        reason: reason.trim() || undefined,
        remarks: remarks.trim() || undefined,
      })

      setSuccessResult(result)
      if (onReworkInitiated) {
        onReworkInitiated(result)
      }
    } catch (err) {
      setSubmissionError(
        errorMessage(err) || "Failed to initiate rework operation. Check server requirements."
      )
    } finally {
      setSubmitting(false)
    }
  }

  if (!isOpen) return null

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 p-4 backdrop-blur-sm overflow-y-auto">
      <div className="relative w-full max-w-2xl rounded-2xl border border-zinc-800 bg-zinc-950 p-6 shadow-2xl text-white my-8">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-zinc-800/80 pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-400">
              <Wrench className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold tracking-tight text-white">
                Send Finished Stock to Rework
              </h2>
              <p className="text-xs text-zinc-400 font-mono">
                Stock #{stockPacket.id} • Packet: {stockPacket.packet_number} • {availableQty} units available
              </p>
            </div>
          </div>

          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-zinc-400 hover:bg-zinc-800 hover:text-white transition"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Success View */}
        {successResult ? (
          <div className="mt-6 space-y-5">
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-5 text-center space-y-3">
              <CheckCircle2 className="mx-auto h-8 w-8 text-emerald-400" />
              <h3 className="text-base font-bold text-emerald-300">
                Rework Operation Initiated Successfully!
              </h3>
              <p className="text-xs text-zinc-300 max-w-md mx-auto">
                Operation <span className="font-bold text-white font-mono">{successResult.rework_number}</span> created for <span className="font-bold text-white font-mono">{successResult.input_quantity}</span> units of Packet <span className="font-mono text-emerald-300 font-semibold">{successResult.source_packet_number}</span>.
              </p>
              
              <div className="grid grid-cols-2 gap-2 text-left bg-zinc-900/60 p-3 rounded-lg border border-emerald-500/20 text-xs font-mono">
                <div>
                  <span className="text-zinc-500 block text-[10px]">Operation Number:</span>
                  <span className="text-white font-semibold">{successResult.rework_number}</span>
                </div>
                <div>
                  <span className="text-zinc-500 block text-[10px]">Rework Status:</span>
                  <span className="text-amber-400 font-semibold">{successResult.status}</span>
                </div>
                <div>
                  <span className="text-zinc-500 block text-[10px]">Assigned Job Card:</span>
                  <span className="text-purple-300 font-semibold">{successResult.job_card_number || `Job Card #${successResult.rework_job_card}`}</span>
                </div>
                <div>
                  <span className="text-zinc-500 block text-[10px]">Destination Order:</span>
                  <span className="text-zinc-300">{successResult.destination_order_number || "Unreserved Finished Stock"}</span>
                </div>
              </div>

              <div className="text-[11px] text-zinc-400 text-left pt-1 space-y-1">
                <p>
                  • Source stock is now locked in <code className="text-amber-400">UNDER_REWORK</code> status.
                </p>
                <p>
                  • A <code className="text-lime-400">SENT_TO_REWORK</code> movement has been recorded in Finished Stock history.
                </p>
                <p>
                  • An internal rework Job Card (<code className="text-zinc-200">is_rework=True</code>) and Batch have been created for shop-floor tracking.
                </p>
                <p>
                  • Source stock will only be consumed upon successful QC reinspection and quantity reconciliation.
                </p>
              </div>
            </div>

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg bg-zinc-800 px-4 py-2 text-xs font-semibold text-white hover:bg-zinc-700 transition"
              >
                Close
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-5 space-y-5">
            {/* Loading Detail */}
            {loadingDetail ? (
              <div className="h-28 bg-zinc-900 rounded-lg animate-pulse" />
            ) : (
              <>
                {/* Context Box 1: Product & Identity Distinct Display */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-xl border border-zinc-800 bg-zinc-900/50 p-3.5 text-xs">
                  <div>
                    <span className="text-zinc-500 block">Product Identity</span>
                    <span className="font-semibold text-zinc-200">
                      {stockPacket.product_name}
                    </span>
                    <span className="block font-mono text-[11px] text-zinc-400 mt-0.5">
                      Product ID: #{packetDetail?.product || "—"} • Grade: {packetDetail?.quality_grade_display || stockPacket.quality_grade}
                    </span>
                    <div className="mt-2 text-[10px] text-zinc-400 space-y-0.5 font-mono">
                      <div>Finished Stock Entry: <span className="text-zinc-300">#{stockPacket.id}</span></div>
                      <div>Underlying Physical Packet: <span className="text-emerald-400 font-semibold">#{packetDetail?.id || stockPacket.packet}</span> ({stockPacket.packet_number})</div>
                    </div>
                  </div>

                  <div>
                    <span className="text-zinc-500 block">Available Shelf Quantity</span>
                    <span className="text-base font-bold font-mono text-emerald-400">
                      {availableQty.toLocaleString()}{" "}
                      <span className="text-xs font-normal text-zinc-400">units</span>
                    </span>
                    <span className="block text-[11px] text-zinc-400 mt-0.5">
                      Status: <span className="font-mono text-emerald-300 font-medium">IN_STOCK</span> (Unreserved finished stock on shelf)
                    </span>
                  </div>
                </div>

                {/* Context Box 2: Immutable Manufacturing Provenance */}
                <div className="rounded-xl border border-zinc-800/80 bg-zinc-900/30 p-3 text-xs space-y-1">
                  <div className="flex items-center gap-1.5 text-zinc-400 font-medium">
                    <Factory className="h-3.5 w-3.5 text-cyan-400" />
                    <span>Manufacturing Origin (Immutable Source Provenance)</span>
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-zinc-300 font-mono text-[11px] pt-1">
                    <div>
                      <span className="text-zinc-500 block text-[10px]">Orig. Line:</span>
                      {packetDetail?.originating_sales_order_line
                        ? `Line #${packetDetail.originating_sales_order_line}`
                        : "Buffer Stock"}
                    </div>
                    <div>
                      <span className="text-zinc-500 block text-[10px]">Orig. Job Card:</span>
                      {packetDetail?.originating_job_card
                        ? `JC #${packetDetail.originating_job_card}`
                        : packetDetail?.job_card_number || "—"}
                    </div>
                    <div>
                      <span className="text-zinc-500 block text-[10px]">Orig. Batch:</span>
                      {packetDetail?.originating_batch
                        ? `Batch #${packetDetail.originating_batch}`
                        : packetDetail?.batch_number || "—"}
                    </div>
                  </div>
                  <p className="text-[10px] text-zinc-500 pt-0.5">
                    Original manufacturing parameters remain locked and are never overwritten by rework.
                  </p>
                </div>
              </>
            )}

            {/* Ineligibility Alert */}
            {eligibilityError && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-300 flex items-start gap-2.5">
                <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400 mt-0.5" />
                <div>
                  <span className="font-semibold text-rose-200">Packet Ineligible for Rework:</span>
                  <p className="mt-0.5 text-rose-300">{eligibilityError}</p>
                </div>
              </div>
            )}

            {/* Rework Parameters */}
            {!eligibilityError && (
              <div className="space-y-4">
                {/* Mode Selection */}
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-zinc-300">Rework Scope</label>
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setIsPartial(false)
                        setInputQty(String(availableQty))
                      }}
                      className={`flex flex-col items-center justify-center rounded-xl border p-3 text-xs transition ${
                        !isPartial
                          ? "border-amber-500/60 bg-amber-500/10 text-white font-semibold"
                          : "border-zinc-800 bg-zinc-900/60 text-zinc-400 hover:bg-zinc-900"
                      }`}
                    >
                      <span>Full Packet Rework</span>
                      <span className="text-[11px] font-mono text-amber-400 font-normal mt-0.5">
                        {availableQty} units
                      </span>
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setIsPartial(true)
                        if (effectiveInputQty >= availableQty) {
                          setInputQty(String(Math.max(1, Math.floor(availableQty / 2))))
                        }
                      }}
                      className={`flex flex-col items-center justify-center rounded-xl border p-3 text-xs transition ${
                        isPartial
                          ? "border-amber-500/60 bg-amber-500/10 text-white font-semibold"
                          : "border-zinc-800 bg-zinc-900/60 text-zinc-400 hover:bg-zinc-900"
                      }`}
                    >
                      <span>Partial Rework</span>
                      <span className="text-[11px] text-zinc-400 font-normal mt-0.5">
                        Split packet
                      </span>
                    </button>
                  </div>
                </div>

                {/* Partial Quantity Input & Remainder Preview */}
                {isPartial && (
                  <div className="space-y-2 rounded-xl border border-zinc-800 bg-zinc-900/40 p-3.5">
                    <label className="text-xs font-medium text-zinc-300 flex items-center justify-between">
                      <span>Rework Input Quantity (units)</span>
                      <span className="text-[11px] text-zinc-500 font-mono">
                        Available: {availableQty} units
                      </span>
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={availableQty - 1}
                      step={1}
                      value={inputQty}
                      onChange={(e) => setInputQty(e.target.value)}
                      className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-white font-mono focus:border-amber-500 focus:outline-none"
                    />

                    <div className="grid grid-cols-2 gap-2 text-[11px] font-mono pt-1">
                      <div className="bg-zinc-950/80 p-2 rounded border border-zinc-800">
                        <span className="text-zinc-500 block text-[10px]">To Rework:</span>
                        <span className="text-amber-400 font-semibold">{effectiveInputQty} units</span>
                      </div>
                      <div className="bg-zinc-950/80 p-2 rounded border border-zinc-800">
                        <span className="text-zinc-500 block text-[10px]">Remaining on Shelf:</span>
                        <span className="text-emerald-400 font-semibold">{Math.max(0, availableQty - effectiveInputQty)} units</span>
                      </div>
                    </div>

                    <p className="text-[11px] text-zinc-400 pt-0.5">
                      Partial rework will split this packet atomically. The rework portion will transition to <code className="text-amber-300 font-mono">UNDER_REWORK</code>, while the remaining <span className="font-mono text-white font-semibold">{Math.max(0, availableQty - effectiveInputQty)}</span> units stay on shelf in unreserved finished stock under the parent packet.
                    </p>
                  </div>
                )}

                {/* Optional Destination Sales Order Line */}
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-zinc-300 flex items-center justify-between">
                    <span>Destination Sales Order Line <span className="text-zinc-500 font-normal">(Optional)</span></span>
                    {loadingLines && <span className="text-[11px] text-zinc-500">Loading lines...</span>}
                  </label>
                  <select
                    value={selectedLineId}
                    onChange={(e) => setSelectedLineId(e.target.value)}
                    className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs text-white focus:border-amber-500 focus:outline-none"
                  >
                    <option value="">— Unreserved Output (Return to Finished Stock) —</option>
                    {compatibleLines.map((line) => (
                      <option key={line.id} value={line.id}>
                        Order {line.order_number} (Line #{line.id}) • {line.customer_name} • {line.order_packed_quantity} / {line.agreed_fulfilment_quantity || line.quantity} packed
                      </option>
                    ))}
                  </select>
                  <p className="text-[11px] text-zinc-400">
                    If selected, output from rework will be reserved for this destination order upon QC acceptance. Destination order is separate from original manufacturing provenance and does not overwrite it.
                  </p>
                </div>

                {/* Reason & Remarks */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div className="space-y-1.5">
                    <label className="text-xs font-medium text-zinc-300">
                      Rework Reason <span className="text-zinc-500 font-normal">(Optional)</span>
                    </label>
                    <input
                      type="text"
                      maxLength={255}
                      value={reason}
                      onChange={(e) => setReason(e.target.value)}
                      placeholder="e.g. Surface plating / color defect"
                      className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs text-white placeholder-zinc-500 focus:border-amber-500 focus:outline-none"
                    />
                  </div>

                  <div className="space-y-1.5">
                    <label className="text-xs font-medium text-zinc-300">
                      Remarks / Notes <span className="text-zinc-500 font-normal">(Optional)</span>
                    </label>
                    <input
                      type="text"
                      value={remarks}
                      onChange={(e) => setRemarks(e.target.value)}
                      placeholder="e.g. Priority rework batch"
                      className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs text-white placeholder-zinc-500 focus:border-amber-500 focus:outline-none"
                    />
                  </div>
                </div>

                {/* Downstream Invariants Notice */}
                <div className="rounded-xl border border-zinc-800/80 bg-zinc-900/30 p-3 text-xs text-zinc-400 space-y-1">
                  <div className="flex items-center gap-1.5 font-medium text-zinc-300">
                    <Info className="h-3.5 w-3.5 text-blue-400" />
                    <span>Rework Invariants</span>
                  </div>
                  <p className="text-[11px] leading-relaxed">
                    Initiation creates an internal rework Job Card (<code className="text-zinc-300">is_rework=True</code>) and transitions source stock to <code className="text-amber-300">UNDER_REWORK</code>. Source stock is not consumed at initiation. Consumption occurs only after full quantity reconciliation (<code className="text-zinc-300">Input = Loss + Accepted + Rejected</code>) and QC completion.
                  </p>
                </div>
              </div>
            )}

            {/* Error Message */}
            {submissionError && (
              <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-3.5 text-xs text-red-400 flex items-start gap-2">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <div>
                  <span className="font-semibold">Rework initiation failed:</span>
                  <p className="mt-0.5">{submissionError}</p>
                </div>
              </div>
            )}

            {/* Action Buttons */}
            <div className="flex items-center justify-end gap-3 border-t border-zinc-800/80 pt-4">
              <button
                type="button"
                onClick={onClose}
                disabled={submitting}
                className="rounded-lg border border-zinc-700 bg-zinc-900 px-4 py-2 text-xs font-semibold text-zinc-300 hover:bg-zinc-800 transition disabled:opacity-50"
              >
                Cancel
              </button>

              <button
                type="submit"
                disabled={Boolean(validationError) || submitting || Boolean(eligibilityError)}
                className="inline-flex items-center gap-2 rounded-lg bg-amber-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-amber-500 transition active:scale-95 disabled:opacity-50 disabled:pointer-events-none"
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Initiating Rework...
                  </>
                ) : (
                  <>
                    <Wrench className="h-4 w-4" />
                    Confirm & Send to Rework ({effectiveInputQty} units)
                  </>
                )}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
