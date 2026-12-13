"use client"

import { errorMessage } from "@/lib/error-message"

import React, { useState, useEffect, useMemo } from "react"
import {
  X,
  Boxes,
  CheckCircle2,
  AlertCircle,
  Clock,
  ArrowRight,
  ShieldAlert,
  Info,
  Layers,
  Factory,
  FileText,
} from "lucide-react"

import {
  FinishedStockPacket,
  PacketDetail,
  SalesOrderLineSummary,
  getPacketDetail,
  getSalesOrderLines,
  allocateStockPacket,
} from "@/lib/api/stock-client"

interface StockAllocationModalProps {
  isOpen: boolean
  onClose: () => void
  stockPacket: FinishedStockPacket
  initialPacketDetail?: PacketDetail | null
  onAllocated?: (allocatedPacket: FinishedStockPacket) => void
}

export default function StockAllocationModal({
  isOpen,
  onClose,
  stockPacket,
  initialPacketDetail,
  onAllocated,
}: StockAllocationModalProps) {
  const [packetDetail, setPacketDetail] = useState<PacketDetail | null>(
    initialPacketDetail || null
  )
  const [loadingDetail, setLoadingDetail] = useState(!initialPacketDetail)
  const [orderLines, setOrderLines] = useState<SalesOrderLineSummary[]>([])
  const [loadingLines, setLoadingLines] = useState(true)
  const [linesError, setLinesError] = useState<string | null>(null)

  // Form State
  const [selectedLineId, setSelectedLineId] = useState<number | "">("")
  const [isPartial, setIsPartial] = useState(false)
  const [allocationQty, setAllocationQty] = useState<number>(stockPacket.quantity || 1)
  const [reason, setReason] = useState("")

  // Submission State
  const [submitting, setSubmitting] = useState(false)
  const [submissionError, setSubmissionError] = useState<string | null>(null)
  const [successResult, setSuccessResult] = useState<FinishedStockPacket | null>(null)

  // 1. Fetch Packet Detail if not provided
  useEffect(() => {
    // Deferred so no state is set synchronously in the effect; cancelled if deps change.
    const timer = setTimeout(() => {
      if (!isOpen) return
  
      setSuccessResult(null)
      setSubmissionError(null)
      setIsPartial(false)
      setAllocationQty(stockPacket.quantity || 1)
      setReason("")
      setSelectedLineId("")
  
      if (initialPacketDetail) {
        setPacketDetail(initialPacketDetail)
        setLoadingDetail(false)
      } else if (stockPacket.packet) {
        setLoadingDetail(true)
        getPacketDetail(stockPacket.packet)
          .then((data) => setPacketDetail(data))
          .catch((err) => {
            console.error("Failed to load packet detail:", err)
          })
          .finally(() => setLoadingDetail(false))
      }
      }, 0)
    return () => clearTimeout(timer)
  }, [isOpen, stockPacket, initialPacketDetail])

  // 2. Fetch Sales Order Lines
  useEffect(() => {
    // Deferred so no state is set synchronously in the effect; cancelled if deps change.
    const timer = setTimeout(() => {
      if (!isOpen) return
  
      setLoadingLines(true)
      setLinesError(null)
      getSalesOrderLines()
        .then((data) => setOrderLines(Array.isArray(data) ? data : []))
        .catch((err) => {
          setLinesError(errorMessage(err) || "Failed to load sales order lines.")
        })
        .finally(() => setLoadingLines(false))
      }, 0)
    return () => clearTimeout(timer)
  }, [isOpen])

  // 3. Filter Sales Order Lines strictly by Product ID matching
  const targetProductId = packetDetail?.product

  const compatibleLines = useMemo(() => {
    if (!targetProductId) return []

    return orderLines.filter((line) => {
      // Must strictly match Product ID
      if (line.product !== targetProductId) return false

      // Exclude terminal lines
      if (["FULFILLED", "CANCELLED"].includes(line.fulfilment_status)) return false

      // Exclude lines where ordered capacity is already fully packed
      const targetQty = line.agreed_fulfilment_quantity || line.quantity
      if (line.order_packed_quantity >= targetQty) return false

      return true
    })
  }, [orderLines, targetProductId])

  const selectedLine = useMemo(() => {
    if (!selectedLineId) return null
    return compatibleLines.find((l) => l.id === Number(selectedLineId)) || null
  }, [compatibleLines, selectedLineId])

  // Effective requested allocation quantity
  const effectiveAllocQty = isPartial ? Number(allocationQty) : stockPacket.quantity

  // Validation
  const validationError = useMemo(() => {
    if (!selectedLineId) {
      return "Please select a destination Sales Order Line."
    }
    if (!effectiveAllocQty || effectiveAllocQty <= 0) {
      return "Allocation quantity must be greater than zero."
    }
    if (effectiveAllocQty > stockPacket.quantity) {
      return `Allocation quantity (${effectiveAllocQty}) cannot exceed available stock (${stockPacket.quantity}).`
    }
    return null
  }, [selectedLineId, effectiveAllocQty, stockPacket.quantity])

  // Handle Submit
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (validationError || !selectedLineId || submitting) return

    setSubmitting(true)
    setSubmissionError(null)

    try {
      const result = await allocateStockPacket(stockPacket.id, {
        sales_order_line_id: Number(selectedLineId),
        quantity: isPartial ? effectiveAllocQty : undefined,
        reason: reason.trim() || undefined,
      })

      setSuccessResult(result)
      if (onAllocated) {
        onAllocated(result)
      }
    } catch (err) {
      setSubmissionError(errorMessage(err) || "Allocation failed. Check server requirements.")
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
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-purple-500/10 border border-purple-500/20 text-purple-400">
              <Boxes className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold tracking-tight text-white">
                Allocate Finished Stock to Sales Order
              </h2>
              <p className="text-xs text-zinc-400 font-mono">
                Packet: {stockPacket.packet_number} • {stockPacket.quantity} units available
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
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-5 text-center space-y-2">
              <CheckCircle2 className="mx-auto h-8 w-8 text-emerald-400" />
              <h3 className="text-base font-bold text-emerald-300">
                Stock Allocated Successfully!
              </h3>
              <p className="text-xs text-zinc-300 max-w-md mx-auto">
                {effectiveAllocQty} units of Packet <span className="font-mono text-white">{stockPacket.packet_number}</span> have been allocated to Sales Order Line #{selectedLineId}.
              </p>
              <div className="pt-2 text-[11px] text-zinc-400 font-mono">
                Stock Record Status: <span className="text-purple-400 font-semibold">{successResult.status}</span> • Allocation Type: <span className="text-zinc-200">{successResult.allocation_type}</span>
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
            {/* Loading Detail / Product */}
            {loadingDetail ? (
              <div className="h-20 bg-zinc-900 rounded-lg animate-pulse" />
            ) : (
              <>
                {/* Context Box 1: Product & Available Stock */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 rounded-xl border border-zinc-800 bg-zinc-900/50 p-3.5 text-xs">
                  <div>
                    <span className="text-zinc-500 block">Product Identity</span>
                    <span className="font-semibold text-zinc-200">
                      {stockPacket.product_name}
                    </span>
                    <span className="block font-mono text-[11px] text-zinc-400 mt-0.5">
                      Product ID: #{packetDetail?.product || "—"} • Grade: {packetDetail?.quality_grade_display || stockPacket.quality_grade}
                    </span>
                  </div>

                  <div>
                    <span className="text-zinc-500 block">Available Quantity on Shelf</span>
                    <span className="text-base font-bold font-mono text-emerald-400">
                      {stockPacket.quantity?.toLocaleString()}{" "}
                      <span className="text-xs font-normal text-zinc-400">units</span>
                    </span>
                    <span className="block text-[11px] text-zinc-500 mt-0.5">
                      Unreserved finished stock on warehouse shelf
                    </span>
                  </div>
                </div>

                {/* Context Box 2: Original Manufacturing Provenance */}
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
                    Original manufacturing parameters remain locked and are never overwritten by destination allocation.
                  </p>
                </div>
              </>
            )}

            {/* Step 1: Select Destination Sales Order Line */}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-zinc-300 flex items-center justify-between">
                <span>1. Select Destination Sales Order Line *</span>
                <span className="text-[11px] text-zinc-500 font-normal">
                  Matching Product ID: #{targetProductId || "..."}
                </span>
              </label>

              {loadingLines ? (
                <div className="h-10 bg-zinc-900 rounded-lg animate-pulse" />
              ) : linesError ? (
                <div className="p-3 text-xs text-red-400 bg-red-500/10 rounded-lg border border-red-500/20">
                  {linesError}
                </div>
              ) : compatibleLines.length === 0 ? (
                <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3.5 text-xs text-amber-300 space-y-1">
                  <div className="flex items-center gap-2 font-semibold">
                    <AlertCircle className="h-4 w-4 shrink-0 text-amber-400" />
                    No Compatible Open Orders Found
                  </div>
                  <p className="text-zinc-400">
                    There are no unfulfilled Sales Order Lines matching Product #{targetProductId} ({stockPacket.product_name}). Stock can only be allocated to open orders requiring this exact product.
                  </p>
                </div>
              ) : (
                <select
                  value={selectedLineId}
                  onChange={(e) => setSelectedLineId(e.target.value ? Number(e.target.value) : "")}
                  className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3.5 py-2 text-xs text-white focus:border-zinc-700 focus:outline-none focus:ring-1 focus:ring-zinc-700"
                >
                  <option value="">-- Choose an open Sales Order Line --</option>
                  {compatibleLines.map((line) => {
                    const targetQty = line.agreed_fulfilment_quantity || line.quantity
                    return (
                      <option key={line.id} value={line.id}>
                        {line.order_number} — Line #{line.id} ({line.customer_name}) | Target: {targetQty}, Packed: {line.order_packed_quantity}
                      </option>
                    )
                  })}
                </select>
              )}
            </div>

            {/* Selected Line Summary Card */}
            {selectedLine && (
              <div className="rounded-lg border border-purple-500/30 bg-purple-500/10 p-3.5 text-xs text-purple-200 space-y-2">
                <div className="flex items-center justify-between font-semibold text-purple-300">
                  <span>Selected Destination Context</span>
                  <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-purple-500/20 border border-purple-500/40">
                    Order: {selectedLine.order_number}
                  </span>
                </div>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-zinc-300 font-mono text-[11px]">
                  <div>
                    <span className="text-zinc-500 block text-[10px]">Customer:</span>
                    <span className="text-white">{selectedLine.customer_name}</span>
                  </div>
                  <div>
                    <span className="text-zinc-500 block text-[10px]">Target Quantity:</span>
                    <span>{selectedLine.agreed_fulfilment_quantity || selectedLine.quantity} units</span>
                  </div>
                  <div>
                    <span className="text-zinc-500 block text-[10px]">Already Packed:</span>
                    <span>{selectedLine.order_packed_quantity} units</span>
                  </div>
                </div>
                <p className="text-[10px] text-zinc-400 pt-1 border-t border-purple-500/20">
                  <span className="font-semibold text-zinc-300">Server-Authoritative Validation:</span> Total uncommitted capacity is validated by the server upon submission to account for existing reserved stock allocations.
                </p>
              </div>
            )}

            {/* Step 2: Allocation Quantity */}
            <div className="space-y-3">
              <label className="text-xs font-medium text-zinc-300 block">
                2. Allocation Quantity Mode
              </label>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <button
                  type="button"
                  onClick={() => {
                    setIsPartial(false)
                    setAllocationQty(stockPacket.quantity)
                  }}
                  className={`rounded-lg border p-3 text-left transition ${
                    !isPartial
                      ? "border-lime-400/50 bg-lime-400/10 text-white font-semibold"
                      : "border-zinc-800 bg-zinc-900/60 text-zinc-400 hover:text-white"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span>Full Packet</span>
                    {!isPartial && <CheckCircle2 className="h-3.5 w-3.5 text-lime-400" />}
                  </div>
                  <div className="mt-1 text-sm font-mono font-bold text-white">
                    {stockPacket.quantity?.toLocaleString()} units
                  </div>
                  <div className="text-[10px] text-zinc-400 mt-0.5">
                    Allocates the entire packet to the order
                  </div>
                </button>

                <button
                  type="button"
                  onClick={() => {
                    setIsPartial(true)
                    if (allocationQty >= stockPacket.quantity) {
                      setAllocationQty(Math.max(1, Math.floor(stockPacket.quantity / 2)))
                    }
                  }}
                  className={`rounded-lg border p-3 text-left transition ${
                    isPartial
                      ? "border-lime-400/50 bg-lime-400/10 text-white font-semibold"
                      : "border-zinc-800 bg-zinc-900/60 text-zinc-400 hover:text-white"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span>Partial Allocation</span>
                    {isPartial && <CheckCircle2 className="h-3.5 w-3.5 text-lime-400" />}
                  </div>
                  <div className="mt-1 text-sm font-mono font-bold text-white">
                    Custom Units
                  </div>
                  <div className="text-[10px] text-zinc-400 mt-0.5">
                    Splits packet into allocated & retained stock
                  </div>
                </button>
              </div>

              {/* Partial Quantity Input */}
              {isPartial && (
                <div className="rounded-lg border border-zinc-800 bg-zinc-900/80 p-3 space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-zinc-300">Requested Allocation Units:</span>
                    <span className="text-zinc-500 text-[11px]">
                      Max available: {stockPacket.quantity}
                    </span>
                  </div>
                  <input
                    type="number"
                    min={1}
                    max={stockPacket.quantity - 1}
                    value={allocationQty}
                    onChange={(e) => setAllocationQty(Number(e.target.value))}
                    className="w-full rounded-md border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-sm font-mono text-white focus:border-zinc-600 focus:outline-none"
                  />
                  <div className="flex justify-between text-[11px] text-zinc-400 pt-1">
                    <span>Allocated to Order: <strong className="text-purple-400">{allocationQty} units</strong></span>
                    <span>Retained on Shelf: <strong className="text-emerald-400">{Math.max(0, stockPacket.quantity - allocationQty)} units</strong></span>
                  </div>
                </div>
              )}
            </div>

            {/* Step 3: Remarks / Reason */}
            <div className="space-y-1.5">
              <label className="text-xs font-medium text-zinc-300 block">
                3. Allocation Reason / Notes (Optional)
              </label>
              <input
                type="text"
                placeholder="e.g. Allocated for urgent shipment request"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                maxLength={255}
                className="w-full rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-white placeholder-zinc-500 focus:border-zinc-700 focus:outline-none"
              />
            </div>

            {/* Error Banner */}
            {submissionError && (
              <div className="rounded-xl border border-red-500/40 bg-red-500/10 p-3.5 text-xs text-red-300 flex items-start gap-2.5">
                <AlertCircle className="h-4 w-4 shrink-0 text-red-400 mt-0.5" />
                <div>
                  <span className="font-semibold text-red-200">Allocation Rejected:</span>
                  <p className="mt-0.5">{submissionError}</p>
                </div>
              </div>
            )}

            {/* Action Buttons */}
            <div className="flex items-center justify-end gap-3 pt-3 border-t border-zinc-800">
              <button
                type="button"
                onClick={onClose}
                disabled={submitting}
                className="rounded-lg border border-zinc-800 bg-zinc-900 px-4 py-2 text-xs font-medium text-zinc-300 hover:bg-zinc-800 transition disabled:opacity-50"
              >
                Cancel
              </button>

              <button
                type="submit"
                disabled={Boolean(validationError) || compatibleLines.length === 0 || submitting}
                className="inline-flex items-center gap-2 rounded-lg bg-purple-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-purple-500 transition disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {submitting ? (
                  <>
                    <span className="h-3.5 w-3.5 border-2 border-white/20 border-t-white rounded-full animate-spin" />
                    Allocating...
                  </>
                ) : (
                  <>
                    Confirm & Allocate Stock
                    <ArrowRight className="h-3.5 w-3.5" />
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
