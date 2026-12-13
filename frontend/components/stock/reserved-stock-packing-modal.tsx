"use client"

import { errorMessage } from "@/lib/error-message"

import React, { useEffect, useState, useMemo } from "react"
import {
  X,
  PackageCheck,
  AlertCircle,
  CheckCircle2,
  Factory,
  Loader2,
  FileText,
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
  packReservedStockPacket,
} from "@/lib/api/stock-client"

interface ReservedStockPackingModalProps {
  isOpen: boolean
  onClose: () => void
  stockPacket: FinishedStockPacket
  initialPacketDetail?: PacketDetail | null
  onPacked?: (result: PacketDetail) => void
}

export default function ReservedStockPackingModal({
  isOpen,
  onClose,
  stockPacket,
  initialPacketDetail,
  onPacked,
}: ReservedStockPackingModalProps) {
  const [packetDetail, setPacketDetail] = useState<PacketDetail | null>(
    initialPacketDetail || null
  )
  const [loadingDetail, setLoadingDetail] = useState(false)
  const [orderLines, setOrderLines] = useState<SalesOrderLineSummary[]>([])
  const [loadingLines, setLoadingLines] = useState(false)

  // Packing mode & form inputs
  const [isPartial, setIsPartial] = useState(false)
  const [packQty, setPackQty] = useState<string>(
    stockPacket.quantity ? String(stockPacket.quantity) : "1"
  )
  const [reason, setReason] = useState("")

  // Submission state
  const [submitting, setSubmitting] = useState(false)
  const [submissionError, setSubmissionError] = useState<string | null>(null)
  const [successResult, setSuccessResult] = useState<PacketDetail | null>(null)

  // 1. Fetch fresh physical Packet details
  useEffect(() => {
    // Deferred so no state is set synchronously in the effect; cancelled if deps change.
    const timer = setTimeout(() => {
      if (!isOpen || !stockPacket) return
  
      setSubmissionError(null)
      setSuccessResult(null)
      setIsPartial(false)
      setPackQty(stockPacket.quantity ? String(stockPacket.quantity) : "1")
      setReason("")
  
      if (initialPacketDetail && initialPacketDetail.sales_order_line) {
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

  // 2. Fetch destination order lines to show line fulfilment context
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

  // Find destination order line
  const destinationLineId = packetDetail?.sales_order_line
  const destLine = useMemo(() => {
    if (!destinationLineId) return null
    return orderLines.find((l) => l.id === destinationLineId) || null
  }, [orderLines, destinationLineId])

  // Eligibility evaluation
  const availableQty = stockPacket.quantity || packetDetail?.units_in_packet || 0
  const effectivePackQty = isPartial ? Number(packQty) : availableQty

  const eligibilityError = useMemo(() => {
    if (loadingDetail) return null
    if (!packetDetail) {
      return "Unable to verify physical packet details."
    }
    if (stockPacket.status !== "RESERVED") {
      return `FinishedStockPacket status is '${stockPacket.status}'. Only 'RESERVED' stock packets can be packed.`
    }
    if (packetDetail.status !== "AVAILABLE") {
      return `Physical Packet status is '${packetDetail.status}'. Only 'AVAILABLE' packets can be packed.`
    }
    if (packetDetail.allocation_type !== "STOCK") {
      if (packetDetail.allocation_type === "ORDER") {
        return "Packet has already been packed for an order (allocation_type is 'ORDER')."
      }
      return `Packet allocation_type is '${packetDetail.allocation_type}'. Only 'STOCK' allocation packets can be packed.`
    }
    if (packetDetail.reservation_status !== "RESERVED") {
      return `Physical Packet reservation_status is '${packetDetail.reservation_status}'. Only 'RESERVED' packets can be packed.`
    }
    if (!packetDetail.sales_order_line) {
      return "Packet is not assigned to any Sales Order Line."
    }
    if (availableQty <= 0) {
      return "Packet has zero available units."
    }
    return null
  }, [loadingDetail, packetDetail, stockPacket.status, availableQty])

  // Form input validation
  const validationError = useMemo(() => {
    if (eligibilityError) return eligibilityError
    if (!effectivePackQty || effectivePackQty <= 0) {
      return "Packing quantity must be greater than zero."
    }
    if (effectivePackQty > availableQty) {
      return `Packing quantity (${effectivePackQty}) cannot exceed reserved quantity (${availableQty}).`
    }
    return null
  }, [eligibilityError, effectivePackQty, availableQty])

  // Handle Submit
  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (validationError || submitting || !packetDetail) return

    setSubmitting(true)
    setSubmissionError(null)

    try {
      const result = await packReservedStockPacket(packetDetail.id, {
        sales_order_line_id: packetDetail.sales_order_line || undefined,
        quantity: isPartial ? effectivePackQty : undefined,
        reason: reason.trim() || undefined,
      })

      setSuccessResult(result)
      if (onPacked) {
        onPacked(result)
      }
    } catch (err) {
      setSubmissionError(
        errorMessage(err) || "Failed to pack reserved stock. Verify server requirements."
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
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
              <PackageCheck className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold tracking-tight text-white">
                Pack Reserved Stock for Sales Order
              </h2>
              <p className="text-xs text-zinc-400 font-mono">
                Stock #{stockPacket.id} • Packet: {stockPacket.packet_number} • {availableQty} units reserved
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
                Reserved Stock Packed Successfully!
              </h3>
              <p className="text-xs text-zinc-300 max-w-md mx-auto">
                Successfully packed <span className="font-bold text-white font-mono">{successResult.units_in_packet}</span> units into Packet <span className="font-mono text-emerald-300 font-semibold">{successResult.packet_number}</span> for Sales Order Line #{successResult.sales_order_line}.
              </p>
              
              <div className="grid grid-cols-2 gap-2 text-left bg-zinc-900/60 p-3 rounded-lg border border-emerald-500/20 text-xs font-mono">
                <div>
                  <span className="text-zinc-500 block text-[10px]">Packed Packet ID:</span>
                  <span className="text-white font-semibold">#{successResult.id}</span>
                </div>
                <div>
                  <span className="text-zinc-500 block text-[10px]">Allocation Type:</span>
                  <span className="text-purple-400 font-semibold">{successResult.allocation_type} (ORDER)</span>
                </div>
                <div>
                  <span className="text-zinc-500 block text-[10px]">Physical Status:</span>
                  <span className="text-emerald-400 font-semibold">{successResult.status} (AVAILABLE)</span>
                </div>
                <div>
                  <span className="text-zinc-500 block text-[10px]">Reservation Status:</span>
                  <span className="text-zinc-300">{successResult.reservation_status}</span>
                </div>
              </div>

              <div className="text-[11px] text-zinc-400 text-left pt-1 space-y-1">
                <p>
                  • A <code className="text-lime-400">STOCK_OUT</code> movement has been recorded in Finished Stock history.
                </p>
                <p>
                  • The destination Sales Order Line&apos;s <code className="text-zinc-200">order_packed_quantity</code> has been credited.
                </p>
                <p>
                  • Packet remains physically in the warehouse (<code className="text-zinc-200">AVAILABLE</code>) awaiting dispatch creation.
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
                    <span className="text-zinc-500 block">Reserved Quantity on Shelf</span>
                    <span className="text-base font-bold font-mono text-purple-400">
                      {availableQty.toLocaleString()}{" "}
                      <span className="text-xs font-normal text-zinc-400">units</span>
                    </span>
                    <span className="block text-[11px] text-zinc-400 mt-0.5">
                      Status: <span className="font-mono text-purple-300 font-medium">RESERVED</span> (STOCK allocation awaiting packing)
                    </span>
                  </div>
                </div>

                {/* Context Box 2: Destination Sales Order & Progress */}
                <div className="rounded-xl border border-purple-500/30 bg-purple-500/5 p-3.5 text-xs space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-purple-300 flex items-center gap-1.5">
                      <Boxes className="h-3.5 w-3.5 text-purple-400" />
                      Destination Sales Order Requirement
                    </span>
                    <span className="text-[11px] font-mono text-zinc-400">
                      Line #{packetDetail?.sales_order_line || "—"}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-[11px]">
                    <div>
                      <span className="text-zinc-500 block text-[10px]">Order Number:</span>
                      <span className="font-mono text-white font-medium">
                        {packetDetail?.sales_order_number || destLine?.order_number || "—"}
                      </span>
                    </div>
                    <div>
                      <span className="text-zinc-500 block text-[10px]">Customer:</span>
                      <span className="text-zinc-200">
                        {packetDetail?.customer_name || stockPacket.customer_name || destLine?.customer_name || "—"}
                      </span>
                    </div>
                    <div>
                      <span className="text-zinc-500 block text-[10px]">Line Packing Progress:</span>
                      <span className="font-mono text-zinc-300">
                        {destLine
                          ? `${destLine.order_packed_quantity} / ${destLine.agreed_fulfilment_quantity || destLine.quantity} packed`
                          : "Loading line..."}
                      </span>
                    </div>
                  </div>
                </div>

                {/* Context Box 3: Immutable Manufacturing Provenance */}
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
                    Original manufacturing parameters remain locked and are not overwritten during packing.
                  </p>
                </div>
              </>
            )}

            {/* Ineligibility Alert */}
            {eligibilityError && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-300 flex items-start gap-2.5">
                <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400 mt-0.5" />
                <div>
                  <span className="font-semibold text-rose-200">Packet Ineligible for Packing:</span>
                  <p className="mt-0.5 text-rose-300">{eligibilityError}</p>
                </div>
              </div>
            )}

            {/* Packing Mode: Full vs Partial */}
            {!eligibilityError && (
              <div className="space-y-4">
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-zinc-300">Packing Mode</label>
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        setIsPartial(false)
                        setPackQty(String(availableQty))
                      }}
                      className={`flex flex-col items-center justify-center rounded-xl border p-3 text-xs transition ${
                        !isPartial
                          ? "border-emerald-500/60 bg-emerald-500/10 text-white font-semibold"
                          : "border-zinc-800 bg-zinc-900/60 text-zinc-400 hover:bg-zinc-900"
                      }`}
                    >
                      <span>Pack Entire Reserved Packet</span>
                      <span className="text-[11px] font-mono text-emerald-400 font-normal mt-0.5">
                        {availableQty} units
                      </span>
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        setIsPartial(true)
                        if (effectivePackQty >= availableQty) {
                          setPackQty(String(Math.max(1, Math.floor(availableQty / 2))))
                        }
                      }}
                      className={`flex flex-col items-center justify-center rounded-xl border p-3 text-xs transition ${
                        isPartial
                          ? "border-emerald-500/60 bg-emerald-500/10 text-white font-semibold"
                          : "border-zinc-800 bg-zinc-900/60 text-zinc-400 hover:bg-zinc-900"
                      }`}
                    >
                      <span>Partial Packing</span>
                      <span className="text-[11px] text-zinc-400 font-normal mt-0.5">
                        Split packet
                      </span>
                    </button>
                  </div>
                </div>

                {/* Partial Quantity Input */}
                {isPartial && (
                  <div className="space-y-1.5 rounded-xl border border-zinc-800 bg-zinc-900/40 p-3.5">
                    <label className="text-xs font-medium text-zinc-300 flex items-center justify-between">
                      <span>Quantity to Pack (units)</span>
                      <span className="text-[11px] text-zinc-500">
                        Max: {availableQty} units
                      </span>
                    </label>
                    <input
                      type="number"
                      min={1}
                      max={availableQty}
                      step={1}
                      value={packQty}
                      onChange={(e) => setPackQty(e.target.value)}
                      className="w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-white font-mono focus:border-emerald-500 focus:outline-none"
                    />
                    <p className="text-[11px] text-zinc-400 pt-1">
                      Remaining <span className="font-mono text-zinc-200">{Math.max(0, availableQty - effectivePackQty)}</span> units will remain in reserved stock under the parent packet.
                    </p>
                  </div>
                )}

                {/* Optional Reason / Remarks */}
                <div className="space-y-1.5">
                  <label className="text-xs font-medium text-zinc-300">
                    Remarks / Packing Notes <span className="text-zinc-500 font-normal">(Optional)</span>
                  </label>
                  <input
                    type="text"
                    maxLength={255}
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    placeholder="e.g. Regular shipment batch packing"
                    className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-xs text-white placeholder-zinc-500 focus:border-emerald-500 focus:outline-none"
                  />
                </div>

                {/* Invariants & Notice */}
                <div className="rounded-xl border border-zinc-800/80 bg-zinc-900/30 p-3 text-xs text-zinc-400 space-y-1">
                  <div className="flex items-center gap-1.5 font-medium text-zinc-300">
                    <Info className="h-3.5 w-3.5 text-blue-400" />
                    <span>Downstream Invariants</span>
                  </div>
                  <p className="text-[11px] leading-relaxed">
                    Packing changes allocation from <code className="text-zinc-300">STOCK</code> to <code className="text-purple-300">ORDER</code> and credits the Sales Order Line&apos;s packed count. The packet remains <code className="text-emerald-300">AVAILABLE</code> in the warehouse. Packing is not dispatch; dispatch and invoice creation occur separately in the Dispatch module.
                  </p>
                </div>
              </div>
            )}

            {/* Error Message */}
            {submissionError && (
              <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-3.5 text-xs text-red-400 flex items-start gap-2">
                <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
                <div>
                  <span className="font-semibold">Packing failed:</span>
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
                className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-emerald-500 transition active:scale-95 disabled:opacity-50 disabled:pointer-events-none"
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Packing Stock...
                  </>
                ) : (
                  <>
                    <PackageCheck className="h-4 w-4" />
                    Confirm & Pack Stock ({effectivePackQty} units)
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
