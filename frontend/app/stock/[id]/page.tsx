"use client"

import { errorMessage } from "@/lib/error-message"

import React, { useEffect, useState, use, useCallback } from "react"
import Link from "next/link"
import {
  ArrowLeft,
  Package,
  History,
  AlertCircle,
  Factory,
  RefreshCw,
  ExternalLink,
  Info,
  GitBranch,
  FileText,
  AlertTriangle,
  Boxes,
  PackageCheck,
  Wrench,
} from "lucide-react"

import {
  FinishedStockPacket,
  PacketDetail,
  FinishedStockMovement,
  getFinishedStockDetail,
  getPacketDetail,
  getStockMovements,
  classifyStockState,
  formatMovementType,
} from "@/lib/api/stock-client"
import StockAllocationModal from "@/components/stock/stock-allocation-modal"
import ReservedStockPackingModal from "@/components/stock/reserved-stock-packing-modal"
import StockReworkInitiationModal from "@/components/stock/stock-rework-initiation-modal"

interface PageProps {
  params: Promise<{
    id: string
  }>
}

export default function StockPacketDetailPage({ params }: PageProps) {
  const resolvedParams = use(params)
  const stockPacketId = resolvedParams.id

  const [stockRecord, setStockRecord] = useState<FinishedStockPacket | null>(null)
  const [packetDetail, setPacketDetail] = useState<PacketDetail | null>(null)
  const [movements, setMovements] = useState<FinishedStockMovement[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [isAllocateModalOpen, setIsAllocateModalOpen] = useState(false)
  const [isPackModalOpen, setIsPackModalOpen] = useState(false)
  const [isReworkModalOpen, setIsReworkModalOpen] = useState(false)

  const fetchLoadData = useCallback(async () => {
    try {
      // 1. Fetch FinishedStockPacket record by route ID
      const stockData = await getFinishedStockDetail(stockPacketId)
      setStockRecord(stockData)

      // 2. Fetch full underlying Packet details using stockData.packet (physical Packet PK)
      if (stockData && stockData.packet) {
        const [packetData, allMovements] = await Promise.all([
          getPacketDetail(stockData.packet),
          getStockMovements().catch(() => [] as FinishedStockMovement[]),
        ])
        setPacketDetail(packetData)

        // 3. Filter movement records strictly by the underlying physical Packet ID
        const filteredMovements = allMovements.filter(
          (m) => m.packet === stockData.packet
        )
        // Sort descending by ID
        filteredMovements.sort((a, b) => b.id - a.id)
        setMovements(filteredMovements)
      }
    } catch (err) {
      setError(errorMessage(err) || "Failed to load stock packet details.")
    } finally {
      setLoading(false)
    }
  }, [stockPacketId])

  // Manual reloads show the spinner again; the first load starts in the loading state.
  const loadData = () => {
    setLoading(true)
    setError(null)
    return fetchLoadData()
  }

  useEffect(() => {
    // Started after the render (not inside the effect body); cancelled on unmount.
    const timer = setTimeout(fetchLoadData, 0)
    return () => clearTimeout(timer)
  }, [fetchLoadData])

  // Comprehensive business state classification using both stock record and physical packet
  const classification = stockRecord
    ? classifyStockState({
        status: stockRecord.status,
        allocation_type: packetDetail?.allocation_type || stockRecord.allocation_type,
        physical_status: packetDetail?.status,
        reservation_status: packetDetail?.reservation_status,
      })
    : null

  // Allocatable when shelf stock is available, unreserved, and has positive quantity
  const isAllocatable =
    Boolean(stockRecord) &&
    stockRecord?.status === "IN_STOCK" &&
    (packetDetail?.allocation_type || stockRecord?.allocation_type) === "STOCK" &&
    (!packetDetail || (packetDetail.status === "AVAILABLE" && packetDetail.reservation_status === "UNRESERVED")) &&
    (stockRecord?.quantity || 0) > 0

  // Packable when stock is reserved for an order line, unpacketized (STOCK allocation), and physical packet is available
  const isPackable =
    Boolean(stockRecord) &&
    stockRecord?.status === "RESERVED" &&
    (packetDetail?.allocation_type || stockRecord?.allocation_type) === "STOCK" &&
    packetDetail?.status === "AVAILABLE" &&
    packetDetail?.reservation_status === "RESERVED" &&
    Boolean(packetDetail?.sales_order_line) &&
    (stockRecord?.quantity || 0) > 0

  // Reworkable when shelf stock is available, unreserved, and has positive quantity
  const isReworkable =
    Boolean(stockRecord) &&
    stockRecord?.status === "IN_STOCK" &&
    (packetDetail?.allocation_type || stockRecord?.allocation_type) === "STOCK" &&
    (!packetDetail || (packetDetail.status === "AVAILABLE" && packetDetail.reservation_status === "UNRESERVED")) &&
    (stockRecord?.quantity || 0) > 0

  return (
    <div className="space-y-6 p-6 md:p-8 text-white max-w-6xl mx-auto">
      {/* Back link & Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-zinc-800 pb-4">
        <Link
          href="/stock"
          className="inline-flex items-center gap-2 text-xs font-medium text-zinc-400 hover:text-white transition"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to Finished Stock
        </Link>

        <button
          onClick={loadData}
          disabled={loading}
          className="inline-flex items-center gap-1.5 self-start sm:self-auto rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-zinc-300 hover:bg-zinc-800 transition disabled:opacity-50"
        >
          <RefreshCw className={`h-3 w-3 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {/* Error state */}
      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-5 text-sm text-red-400 flex items-start gap-3">
          <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
          <div>
            <h2 className="font-semibold">Unable to load stock packet details</h2>
            <p className="mt-1 text-xs opacity-90">{error}</p>
          </div>
        </div>
      )}

      {/* Loading state */}
      {loading && !stockRecord && (
        <div className="space-y-6 animate-pulse">
          <div className="h-10 bg-zinc-900 rounded-lg w-1/3" />
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="h-64 bg-zinc-900/60 rounded-xl" />
            <div className="h-64 bg-zinc-900/60 rounded-xl" />
          </div>
        </div>
      )}

      {/* Detail Content */}
      {!loading && stockRecord && (
        <>
          {/* Header Banner */}
          <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between rounded-xl border border-zinc-800 bg-zinc-950 p-6">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-3">
                <h1 className="text-2xl font-bold tracking-tight text-white font-mono">
                  {stockRecord.packet_number}
                </h1>
                {classification && (
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-semibold ${classification.badgeClass}`}
                    title={classification.description}
                  >
                    <span className={`h-1.5 w-1.5 rounded-full ${classification.dotClass}`} />
                    {classification.label}
                  </span>
                )}
              </div>
              <p className="text-sm text-zinc-400">
                {stockRecord.product_name}
                {stockRecord.customer_name ? ` • Customer: ${stockRecord.customer_name}` : ""}
              </p>
            </div>

            <div className="flex items-center gap-4">
              <div className="text-right">
                <span className="text-xs uppercase text-zinc-500 font-medium">Quantity</span>
                <div className="text-2xl font-bold font-mono text-white">
                  {stockRecord.quantity?.toLocaleString()}{" "}
                  <span className="text-xs font-normal text-zinc-400">units</span>
                </div>
              </div>

              {isAllocatable && (
                <button
                  type="button"
                  onClick={() => setIsAllocateModalOpen(true)}
                  className="inline-flex items-center gap-2 rounded-lg bg-purple-600 px-4 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-purple-500 transition active:scale-95"
                >
                  <Boxes className="h-4 w-4" />
                  Allocate to Order
                </button>
              )}

              {isPackable && (
                <button
                  type="button"
                  onClick={() => setIsPackModalOpen(true)}
                  className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-emerald-500 transition active:scale-95"
                >
                  <PackageCheck className="h-4 w-4" />
                  Pack Reserved Stock
                </button>
              )}

              {isReworkable && (
                <button
                  type="button"
                  onClick={() => setIsReworkModalOpen(true)}
                  className="inline-flex items-center gap-2 rounded-lg bg-amber-600 px-4 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-amber-500 transition active:scale-95"
                >
                  <Wrench className="h-4 w-4" />
                  Send to Rework
                </button>
              )}
            </div>
          </div>

          {/* Inconsistent State Exception Banner */}
          {classification?.key === "UNKNOWN_EXCEPTION" && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-xs text-rose-300 flex items-start gap-3">
              <AlertTriangle className="h-5 w-5 shrink-0 text-rose-400 mt-0.5" />
              <div className="space-y-1">
                <span className="font-semibold text-rose-200">State Inconsistency Exception Detected</span>
                <p className="opacity-90">{classification.description}</p>
                <p className="text-[11px] text-zinc-400">
                  The stock-record state (<code className="font-mono text-zinc-300">{stockRecord.status}</code>) and physical packet state (<code className="font-mono text-zinc-300">{packetDetail?.status || "—"}</code> / <code className="font-mono text-zinc-300">{packetDetail?.reservation_status || "—"}</code>) have conflicting statuses. This packet requires manual audit before operational transactions.
                </p>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Card A: Stock & Physical Identity */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
              <div className="flex items-center gap-2 border-b border-zinc-800/80 pb-3 text-sm font-semibold text-zinc-200">
                <Package className="h-4 w-4 text-lime-400" />
                Stock & Physical Identity
              </div>

              <div className="grid grid-cols-2 gap-y-3.5 gap-x-4 text-xs">
                <div>
                  <span className="text-zinc-500 block">Finished Stock ID</span>
                  <span className="font-mono text-zinc-300 font-medium">#{stockRecord.id}</span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Underlying Packet ID</span>
                  <span className="font-mono text-zinc-300 font-medium">#{stockRecord.packet}</span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Product ID</span>
                  <span className="font-mono text-zinc-300 font-medium">
                    {packetDetail?.product ? `#${packetDetail.product}` : "—"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Quality Grade</span>
                  <span className="font-medium text-zinc-200">
                    {packetDetail?.quality_grade_display || stockRecord.quality_grade || "FIRST_QUALITY"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Stock-Record Status</span>
                  <span className="font-mono font-medium text-zinc-300">
                    {stockRecord.status}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Physical Packet Status</span>
                  <span className="font-mono font-medium text-zinc-300">
                    {packetDetail?.status || "—"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Allocation Type</span>
                  <span className="font-mono font-medium text-zinc-300">
                    {packetDetail?.allocation_type || stockRecord.allocation_type}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Reservation Status</span>
                  <span className="font-mono font-medium text-zinc-300">
                    {packetDetail?.reservation_status || "—"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Added to Stock Date</span>
                  <span className="text-zinc-300 font-medium">
                    {stockRecord.added_to_stock_date || "—"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Manufacture Date</span>
                  <span className="text-zinc-300 font-medium">
                    {packetDetail?.manufacture_date || "—"}
                  </span>
                </div>
              </div>
            </div>

            {/* Card B: Order Association */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
              <div className="flex items-center gap-2 border-b border-zinc-800/80 pb-3 text-sm font-semibold text-zinc-200">
                <FileText className="h-4 w-4 text-purple-400" />
                Order Association
              </div>

              <div className="space-y-4 text-xs">
                {/* Destination Order */}
                <div className="rounded-lg border border-purple-500/20 bg-purple-500/5 p-3 space-y-2">
                  <div className="flex items-center justify-between text-purple-300 font-semibold">
                    <span>Destination Allocation Context</span>
                    <span className="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded border border-purple-500/30 bg-purple-500/20">
                      Destination
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-zinc-300">
                    <div>
                      <span className="text-zinc-500 block">Assigned Order Line</span>
                      <span className="font-mono">
                        {packetDetail?.sales_order_line
                          ? `Line #${packetDetail.sales_order_line}`
                          : "None (Free stock)"}
                      </span>
                    </div>
                    <div>
                      <span className="text-zinc-500 block">Sales Order Number</span>
                      <span className="font-medium">
                        {packetDetail?.sales_order_number || "—"}
                      </span>
                    </div>
                  </div>
                  <p className="text-[11px] text-zinc-400">
                    {packetDetail?.sales_order_line
                      ? "This packet is designated to fulfill the destination sales order above."
                      : "Unreserved: This packet is not assigned to any customer order."}
                  </p>
                </div>

                {/* Originating Order */}
                <div className="rounded-lg border border-zinc-800 bg-zinc-900/40 p-3 space-y-2">
                  <div className="flex items-center justify-between text-zinc-300 font-semibold">
                    <span>Originating Manufacturing Source</span>
                    <span className="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded border border-zinc-700 bg-zinc-800 text-zinc-400">
                      Provenance Origin
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-2 text-zinc-300">
                    <div>
                      <span className="text-zinc-500 block">Originating Order Line</span>
                      <span className="font-mono">
                        {packetDetail?.originating_sales_order_line
                          ? `Line #${packetDetail.originating_sales_order_line}`
                          : "Stock Buffer / Unspecified"}
                      </span>
                    </div>
                    <div>
                      <span className="text-zinc-500 block">Originating Customer</span>
                      <span>{packetDetail?.customer_name || stockRecord.customer_name || "—"}</span>
                    </div>
                  </div>
                  <p className="text-[11px] text-zinc-500">
                    Immutable provenance: The original order line for which this material was produced.
                  </p>
                </div>
              </div>
            </div>

            {/* Card C: Manufacturing Provenance */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
              <div className="flex items-center gap-2 border-b border-zinc-800/80 pb-3 text-sm font-semibold text-zinc-200">
                <Factory className="h-4 w-4 text-cyan-400" />
                Manufacturing Provenance
              </div>

              <div className="grid grid-cols-2 gap-y-3.5 gap-x-4 text-xs">
                <div>
                  <span className="text-zinc-500 block">Originating Job Card</span>
                  <span className="font-mono text-zinc-300 font-medium">
                    {packetDetail?.originating_job_card
                      ? `JC #${packetDetail.originating_job_card}`
                      : packetDetail?.job_card_number || "—"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Originating Batch</span>
                  <span className="font-mono text-zinc-300 font-medium">
                    {packetDetail?.originating_batch
                      ? `Batch #${packetDetail.originating_batch}`
                      : packetDetail?.batch_number || "—"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Production Batch Ref</span>
                  {packetDetail?.batch ? (
                    <Link
                      href={`/production/batches/${packetDetail.batch}`}
                      className="inline-flex items-center gap-1 font-mono text-blue-400 hover:text-blue-300 font-medium"
                    >
                      {packetDetail.batch_number || `Batch #${packetDetail.batch}`}
                      <ExternalLink className="h-3 w-3" />
                    </Link>
                  ) : (
                    <span className="text-zinc-500">—</span>
                  )}
                </div>

                <div>
                  <span className="text-zinc-500 block">Inspection ID</span>
                  <span className="font-mono text-zinc-300 font-medium">
                    {packetDetail?.inspection_id || packetDetail?.inspection ? `#${packetDetail.inspection_id || packetDetail.inspection}` : "—"}
                  </span>
                </div>

                <div className="col-span-2 pt-1 border-t border-zinc-800/60">
                  <span className="text-zinc-500 block">Remarks / Notes</span>
                  <span className="text-zinc-400 italic">
                    {packetDetail?.remarks || "No production remarks recorded."}
                  </span>
                </div>
              </div>
            </div>

            {/* Card D: Split Lineage */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
              <div className="flex items-center gap-2 border-b border-zinc-800/80 pb-3 text-sm font-semibold text-zinc-200">
                <GitBranch className="h-4 w-4 text-amber-400" />
                Split Lineage & Classification
              </div>

              <div className="space-y-3 text-xs">
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <span className="text-zinc-500 block">Split Packet?</span>
                    <span className="font-medium text-zinc-200">
                      {packetDetail?.is_split_packet ? (
                        <span className="text-amber-400 font-semibold">Yes (Split Child)</span>
                      ) : (
                        "No (Original Packet)"
                      )}
                    </span>
                  </div>

                  <div>
                    <span className="text-zinc-500 block">Parent Packet</span>
                    <span className="font-mono text-zinc-200">
                      {packetDetail?.parent_packet ? (
                        <span className="text-amber-400">
                          Packet #{packetDetail.parent_packet}
                        </span>
                      ) : (
                        "None (Root)"
                      )}
                    </span>
                  </div>

                  <div>
                    <span className="text-zinc-500 block">Partial Packet?</span>
                    <span className="font-medium text-zinc-200">
                      {packetDetail?.is_partial_packet ? "Yes (Partial)" : "No (Standard Size)"}
                    </span>
                  </div>

                  <div>
                    <span className="text-zinc-500 block">Rejected Recovery?</span>
                    <span className="font-medium text-zinc-200">
                      {packetDetail?.is_rejected_recovery ? "Yes (Recovery Stock)" : "No"}
                    </span>
                  </div>
                </div>

                {packetDetail?.is_split_packet && (
                  <div className="rounded-md border border-amber-500/20 bg-amber-500/5 p-2.5 text-[11px] text-amber-300 flex items-start gap-2">
                    <Info className="h-4 w-4 shrink-0 mt-0.5 text-amber-400" />
                    <span>
                      This packet was produced by splitting Parent Packet #{packetDetail.parent_packet} during a partial allocation or packing operation.
                    </span>
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Card E: Stock Movement History */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-zinc-800/80 pb-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-zinc-200">
                <History className="h-4 w-4 text-blue-400" />
                Movement Audit Trail
              </div>
              <span className="text-xs text-zinc-500">
                Filtered for Packet #{stockRecord.packet} ({movements.length} {movements.length === 1 ? "record" : "records"})
              </span>
            </div>

            {movements.length === 0 ? (
              <div className="rounded-lg border border-zinc-800/80 bg-zinc-900/30 p-8 text-center text-zinc-500 text-xs">
                <History className="mx-auto h-6 w-6 text-zinc-600 mb-2" />
                <p className="font-medium text-zinc-400">No movement history logged</p>
                <p className="mt-1 text-zinc-600">
                  No stock transactions have been recorded for Packet #{stockRecord.packet}.
                </p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-zinc-800 bg-zinc-900/60 text-zinc-400 font-semibold uppercase tracking-wider">
                    <tr>
                      <th className="px-3.5 py-2.5">Date</th>
                      <th className="px-3.5 py-2.5">Movement Type</th>
                      <th className="px-3.5 py-2.5 text-right">Quantity</th>
                      <th className="px-3.5 py-2.5">Reference Line</th>
                      <th className="px-3.5 py-2.5">Remarks / Audit Note</th>
                      <th className="px-3.5 py-2.5 text-right">User</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-800/60 text-zinc-300">
                    {movements.map((m) => (
                      <tr key={m.id} className="hover:bg-zinc-900/40 transition">
                        <td className="px-3.5 py-3 whitespace-nowrap text-zinc-400 font-mono">
                          {m.date || "—"}
                        </td>

                        <td className="px-3.5 py-3 whitespace-nowrap">
                          <span className="inline-flex items-center gap-1.5 rounded border border-zinc-700 bg-zinc-900 px-2 py-0.5 text-[11px] font-medium text-zinc-200">
                            {formatMovementType(m.movement_type)}
                          </span>
                          <span className="ml-1.5 font-mono text-[10px] text-zinc-500">
                            ({m.movement_type})
                          </span>
                        </td>

                        <td className="px-3.5 py-3 text-right font-mono font-semibold text-white whitespace-nowrap">
                          {m.quantity?.toLocaleString()}{" "}
                          <span className="text-[10px] font-normal text-zinc-500">units</span>
                        </td>

                        <td className="px-3.5 py-3 font-mono text-zinc-400 whitespace-nowrap">
                          {m.reference_id ? `Order Line #${m.reference_id}` : "—"}
                        </td>

                        <td className="px-3.5 py-3 text-zinc-300 max-w-md truncate" title={m.remarks}>
                          {m.remarks || "—"}
                        </td>

                        <td className="px-3.5 py-3 text-right font-mono text-zinc-500 whitespace-nowrap">
                          {m.created_by ? `User #${m.created_by}` : "System"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}

      {/* Stock Allocation Modal */}
      {isAllocateModalOpen && stockRecord && (
        <StockAllocationModal
          isOpen={isAllocateModalOpen}
          onClose={() => setIsAllocateModalOpen(false)}
          stockPacket={stockRecord}
          initialPacketDetail={packetDetail}
          onAllocated={() => {
            loadData()
          }}
        />
      )}

      {/* Reserved Stock Packing Modal */}
      {isPackModalOpen && stockRecord && (
        <ReservedStockPackingModal
          isOpen={isPackModalOpen}
          onClose={() => setIsPackModalOpen(false)}
          stockPacket={stockRecord}
          initialPacketDetail={packetDetail}
          onPacked={() => {
            loadData()
          }}
        />
      )}

      {/* Stock Rework Initiation Modal */}
      {isReworkModalOpen && stockRecord && (
        <StockReworkInitiationModal
          isOpen={isReworkModalOpen}
          onClose={() => setIsReworkModalOpen(false)}
          stockPacket={stockRecord}
          initialPacketDetail={packetDetail}
          onReworkInitiated={() => {
            loadData()
          }}
        />
      )}
    </div>
  )
}
