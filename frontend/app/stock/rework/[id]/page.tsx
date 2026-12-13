"use client"

import { errorMessage } from "@/lib/error-message"

import React, { useEffect, useState, use, useCallback } from "react"
import Link from "next/link"
import {
  ArrowLeft,
  Wrench,
  Package,
  History,
  AlertCircle,
  Factory,
  RefreshCw,
  ExternalLink,
  Info,
  GitBranch,
  ShieldCheck,
  AlertTriangle,
  Boxes,
  CheckCircle2,
  Clock,
  XCircle,
  FileText,
  SlidersHorizontal,
  Trash2,
} from "lucide-react"

import {
  StockReworkOperation,
  StockReworkLineage,
  getReworkOperation,
  getReworkLineage,
  getReworkStatusBadge,
} from "@/lib/api/rework-client"
import RecordProcessLossModal from "@/components/stock/record-process-loss-modal"
import CompleteReworkQCModal from "@/components/stock/complete-rework-qc-modal"
import CancelReworkModal from "@/components/stock/cancel-rework-modal"

interface PageProps {
  params: Promise<{
    id: string
  }>
}

export default function ReworkOperationDetailPage({ params }: PageProps) {
  const resolvedParams = use(params)
  const operationId = resolvedParams.id

  const [operation, setOperation] = useState<StockReworkOperation | null>(null)
  const [lineage, setLineage] = useState<StockReworkLineage | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [isRecordLossModalOpen, setIsRecordLossModalOpen] = useState(false)
  const [isCompleteQCModalOpen, setIsCompleteQCModalOpen] = useState(false)
  const [isCancelModalOpen, setIsCancelModalOpen] = useState(false)

  const fetchLoadData = useCallback(async () => {
    try {
      const [opData, lineageData] = await Promise.all([
        getReworkOperation(operationId),
        getReworkLineage(operationId).catch(() => null),
      ])
      setOperation(opData)
      setLineage(lineageData)
    } catch (err) {
      setError(errorMessage(err) || `Failed to load rework operation #${operationId}.`)
    } finally {
      setLoading(false)
    }
  }, [operationId])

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

  const statusBadge = operation ? getReworkStatusBadge(operation.status) : null

  // Action eligibility mapping strictly matching backend business rules:
  // 1. Process Loss: Allowed only in INITIATED (or IN_PROGRESS) before reinspection is created
  const canRecordLoss =
    Boolean(operation) &&
    (operation?.status === "INITIATED" || operation?.status === "IN_PROGRESS") &&
    operation?.reinspection === null

  // 2. QC Reinspection: Allowed only in REINSPECTION_PENDING (process loss recorded)
  const canCompleteQC =
    Boolean(operation) &&
    operation?.status === "REINSPECTION_PENDING"

  // 3. Cancellation: Allowed only in INITIATED with 0 process loss and no reinspection
  const canCancel =
    Boolean(operation) &&
    operation?.status === "INITIATED" &&
    (operation?.loss_quantity || 0) === 0 &&
    operation?.reinspection === null

  // Quantity conservation calculation
  const inputQty = operation?.input_quantity ?? 0
  const lossQty = operation?.loss_quantity ?? 0
  const reinspection = lineage?.reinspection || null
  const hasReinspectionData =
    reinspection !== null &&
    reinspection.accepted_quantity !== null &&
    reinspection.rejected_quantity !== null

  const acceptedQty = reinspection?.accepted_quantity ?? null
  const rejectedQty = reinspection?.rejected_quantity ?? null

  const totalAccounted =
    hasReinspectionData && acceptedQty !== null && rejectedQty !== null
      ? lossQty + acceptedQty + rejectedQty
      : null

  const isReconciled = totalAccounted !== null && totalAccounted === inputQty

  return (
    <div className="space-y-6 p-6 md:p-8 text-white max-w-6xl mx-auto">
      {/* Top Breadcrumbs & Actions */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-zinc-800 pb-4">
        <div className="flex items-center gap-3">
          <Link
            href="/stock/rework"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-400 hover:text-white transition"
          >
            <ArrowLeft className="h-4 w-4" />
            Back to Rework Operations
          </Link>
          <span className="text-zinc-600">/</span>
          <Link
            href="/stock"
            className="text-xs text-zinc-400 hover:text-white transition"
          >
            Finished Stock
          </Link>
        </div>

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
            <h2 className="font-semibold">Unable to load rework operation</h2>
            <p className="mt-1 text-xs opacity-90">{error}</p>
          </div>
        </div>
      )}

      {/* Loading state */}
      {loading && !operation && (
        <div className="space-y-6 animate-pulse">
          <div className="h-10 bg-zinc-900 rounded-lg w-1/3" />
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="h-64 bg-zinc-900/60 rounded-xl" />
            <div className="h-64 bg-zinc-900/60 rounded-xl" />
          </div>
        </div>
      )}

      {/* Main Detail View */}
      {!loading && operation && (
        <>
          {/* Header Banner */}
          <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between rounded-xl border border-zinc-800 bg-zinc-950 p-6">
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-3">
                <div className="p-2 rounded-lg bg-amber-500/10 border border-amber-500/20 text-amber-400">
                  <Wrench className="h-5 w-5" />
                </div>
                <h1 className="text-2xl font-bold tracking-tight text-white font-mono">
                  {operation.rework_number || `RWK #${operation.id}`}
                </h1>
                {statusBadge && (
                  <span
                    className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-semibold ${statusBadge.badgeClass}`}
                    title={statusBadge.description}
                  >
                    <span className={`h-1.5 w-1.5 rounded-full ${statusBadge.dotClass}`} />
                    {statusBadge.label}
                  </span>
                )}
              </div>
              <p className="text-sm text-zinc-400">
                Target Product: <span className="text-zinc-200 font-medium">{operation.target_product_name || operation.source_product_name}</span>
                {operation.destination_order_number ? ` • Destination Order: ${operation.destination_order_number}` : ""}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-4">
              <div className="text-right">
                <span className="text-xs uppercase text-zinc-500 font-medium">Input Quantity</span>
                <div className="text-2xl font-bold font-mono text-white">
                  {operation.input_quantity?.toLocaleString()}{" "}
                  <span className="text-xs font-normal text-zinc-400">units</span>
                </div>
              </div>

              {operation.output_quantity > 0 && (
                <div className="text-right border-l border-zinc-800 pl-4">
                  <span className="text-xs uppercase text-emerald-500 font-medium">Output Quantity</span>
                  <div className="text-2xl font-bold font-mono text-emerald-400">
                    {operation.output_quantity?.toLocaleString()}{" "}
                    <span className="text-xs font-normal text-zinc-400">units</span>
                  </div>
                </div>
              )}

              {/* Action Buttons */}
              {(canRecordLoss || canCompleteQC || canCancel) && (
                <div className="flex items-center gap-2.5 border-t sm:border-t-0 sm:border-l border-zinc-800 pt-3 sm:pt-0 sm:pl-4">
                  {canRecordLoss && (
                    <button
                      type="button"
                      onClick={() => setIsRecordLossModalOpen(true)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-amber-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-amber-500 transition active:scale-95"
                    >
                      <SlidersHorizontal className="h-4 w-4" />
                      Record Process Loss
                    </button>
                  )}

                  {canCompleteQC && (
                    <button
                      type="button"
                      onClick={() => setIsCompleteQCModalOpen(true)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-emerald-500 transition active:scale-95"
                    >
                      <ShieldCheck className="h-4 w-4" />
                      Complete QC
                    </button>
                  )}

                  {canCancel && (
                    <button
                      type="button"
                      onClick={() => setIsCancelModalOpen(true)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3.5 py-2 text-xs font-semibold text-rose-300 hover:bg-rose-500/20 hover:text-white transition active:scale-95"
                    >
                      <XCircle className="h-4 w-4" />
                      Cancel Rework
                    </button>
                  )}
                </div>
              )}
            </div>
          </div>

          {/* Lifecycle Timeline (Read-Only) */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-zinc-800/80 pb-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-zinc-200">
                <Clock className="h-4 w-4 text-amber-400" />
                Rework Lifecycle Status
              </div>
              <span className="text-[11px] text-zinc-500">
                Current State: <strong className="font-mono text-zinc-300">{operation.status}</strong>
              </span>
            </div>

            {operation.status === "CANCELLED" ? (
              <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-4 text-xs text-rose-300 flex items-start gap-3">
                <XCircle className="h-5 w-5 shrink-0 text-rose-400 mt-0.5" />
                <div>
                  <h3 className="font-semibold text-rose-200">Operation Cancelled</h3>
                  <p className="mt-1 opacity-90">
                    This rework operation was cancelled prior to shop-floor execution or QC reinspection.
                    Allocated source stock has been released back to available inventory.
                  </p>
                  {operation.remarks && (
                    <p className="mt-2 text-zinc-400 italic">
                      Remarks: {operation.remarks}
                    </p>
                  )}
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                {/* Stage 1: Initiated */}
                <div
                  className={`rounded-lg border p-4 text-xs transition ${
                    operation.status === "INITIATED" || operation.status === "IN_PROGRESS"
                      ? "border-amber-500/40 bg-amber-500/10 text-amber-300"
                      : "border-zinc-800 bg-zinc-900/40 text-zinc-400"
                  }`}
                >
                  <div className="flex items-center justify-between font-semibold mb-1">
                    <span>1. Initiated</span>
                    {operation.status === "INITIATED" || operation.status === "IN_PROGRESS" ? (
                      <span className="h-2 w-2 rounded-full bg-amber-400 animate-pulse" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                    )}
                  </div>
                  <p className="text-[11px] opacity-80">
                    Source packet allocated. Awaiting shop-floor processing and loss recording.
                  </p>
                </div>

                {/* Stage 2: Reinspection Pending */}
                <div
                  className={`rounded-lg border p-4 text-xs transition ${
                    operation.status === "REINSPECTION_PENDING"
                      ? "border-purple-500/40 bg-purple-500/10 text-purple-300"
                      : operation.status === "COMPLETED"
                      ? "border-zinc-800 bg-zinc-900/40 text-zinc-400"
                      : "border-zinc-800/60 bg-zinc-900/20 text-zinc-500 opacity-60"
                  }`}
                >
                  <div className="flex items-center justify-between font-semibold mb-1">
                    <span>2. Reinspection Pending</span>
                    {operation.status === "REINSPECTION_PENDING" ? (
                      <span className="h-2 w-2 rounded-full bg-purple-400 animate-pulse" />
                    ) : operation.status === "COMPLETED" ? (
                      <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                    ) : null}
                  </div>
                  <p className="text-[11px] opacity-80">
                    Process loss recorded. Good output submitted to QC for reinspection.
                  </p>
                </div>

                {/* Stage 3: Completed */}
                <div
                  className={`rounded-lg border p-4 text-xs transition ${
                    operation.status === "COMPLETED"
                      ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                      : "border-zinc-800/60 bg-zinc-900/20 text-zinc-500 opacity-60"
                  }`}
                >
                  <div className="flex items-center justify-between font-semibold mb-1">
                    <span>3. Completed</span>
                    {operation.status === "COMPLETED" ? (
                      <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                    ) : null}
                  </div>
                  <p className="text-[11px] opacity-80">
                    QC reinspection finished. Output packets generated and source stock consumed.
                  </p>
                </div>
              </div>
            )}
          </div>

          {/* Cards Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* Card A: Operation Overview */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
              <div className="flex items-center gap-2 border-b border-zinc-800/80 pb-3 text-sm font-semibold text-zinc-200">
                <FileText className="h-4 w-4 text-amber-400" />
                Operation Overview
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <span className="text-zinc-500 block">Operation ID</span>
                  <span className="font-mono text-zinc-200 font-semibold">#{operation.id}</span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Rework Number</span>
                  <span className="font-mono text-zinc-200 font-semibold">{operation.rework_number || "—"}</span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Target Product</span>
                  <span className="text-zinc-200 font-medium">{operation.target_product_name || "—"}</span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Source Product</span>
                  <span className="text-zinc-200 font-medium">{operation.source_product_name || "—"}</span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Input Quantity</span>
                  <span className="font-mono text-white font-semibold">{operation.input_quantity?.toLocaleString()} units</span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Process Loss Quantity</span>
                  <span className="font-mono text-rose-400 font-semibold">
                    {operation.loss_quantity > 0 ? `${operation.loss_quantity.toLocaleString()} units` : "0 units"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Output Quantity</span>
                  <span className="font-mono text-emerald-400 font-semibold">
                    {operation.output_quantity > 0 ? `${operation.output_quantity.toLocaleString()} units` : "—"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Created At</span>
                  <span className="font-mono text-zinc-300">
                    {operation.created_at ? new Date(operation.created_at).toLocaleString() : "—"}
                  </span>
                </div>

                <div className="col-span-2 pt-1 border-t border-zinc-800/60">
                  <span className="text-zinc-500 block">Rework Reason</span>
                  <span className="text-zinc-300">{operation.reason || "No explicit reason specified."}</span>
                </div>

                {operation.remarks && (
                  <div className="col-span-2 pt-1 border-t border-zinc-800/60">
                    <span className="text-zinc-500 block">Remarks</span>
                    <span className="text-zinc-400 italic">{operation.remarks}</span>
                  </div>
                )}
              </div>
            </div>

            {/* Card B: Source Stock Traceability */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
              <div className="flex items-center gap-2 border-b border-zinc-800/80 pb-3 text-sm font-semibold text-zinc-200">
                <Package className="h-4 w-4 text-blue-400" />
                Source Stock Traceability
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <span className="text-zinc-500 block">Physical Packet ID</span>
                  <Link
                    href={`/packing/packets/${operation.source_packet}`}
                    className="inline-flex items-center gap-1 font-mono text-blue-400 hover:text-blue-300 font-medium"
                  >
                    Packet #{operation.source_packet}
                    <ExternalLink className="h-3 w-3" />
                  </Link>
                </div>

                <div>
                  <span className="text-zinc-500 block">Packet Number</span>
                  <span className="font-mono text-zinc-200 font-semibold">
                    {operation.source_packet_number || `PKT-${operation.source_packet}`}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Physical Packet Status</span>
                  <span className="font-mono text-zinc-200">
                    {lineage?.source_packet?.status || "AVAILABLE"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Reservation Status</span>
                  <span className="font-mono text-zinc-200">
                    {lineage?.source_packet?.reservation_status || "—"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Finished Stock Status</span>
                  <span className="font-mono text-amber-400 font-semibold">
                    {lineage?.source_packet?.finished_stock_status || "—"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Original Packet Units</span>
                  <span className="font-mono text-zinc-200 font-semibold">
                    {lineage?.source_packet?.units_in_packet?.toLocaleString() || "—"} units
                  </span>
                </div>

                <div className="col-span-2 rounded-md border border-blue-500/20 bg-blue-500/5 p-2.5 text-[11px] text-blue-300 flex items-start gap-2">
                  <Info className="h-4 w-4 shrink-0 mt-0.5 text-blue-400" />
                  <span>
                    Physical packet status remains available on shop-floor records. The finished stock shelf record transitions to UNDER_REWORK and is only marked CONSUMED once QC passes.
                  </span>
                </div>
              </div>
            </div>

            {/* Card C: Original Manufacturing Provenance */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
              <div className="flex items-center gap-2 border-b border-zinc-800/80 pb-3 text-sm font-semibold text-zinc-200">
                <Factory className="h-4 w-4 text-emerald-400" />
                Original Manufacturing Provenance
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <span className="text-zinc-500 block">Originating Order Line</span>
                  <span className="font-mono text-zinc-200">
                    {lineage?.source_packet?.originating_sales_order_line_id
                      ? `Line #${lineage.source_packet.originating_sales_order_line_id}`
                      : "None (Direct Stock)"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Originating Job Card</span>
                  {lineage?.source_packet?.originating_job_card_id ? (
                    <Link
                      href={`/production/job-cards/${lineage.source_packet.originating_job_card_id}`}
                      className="inline-flex items-center gap-1 font-mono text-blue-400 hover:text-blue-300 font-medium"
                    >
                      JC #{lineage.source_packet.originating_job_card_id}
                      <ExternalLink className="h-3 w-3" />
                    </Link>
                  ) : (
                    <span className="text-zinc-500">—</span>
                  )}
                </div>

                <div>
                  <span className="text-zinc-500 block">Originating Batch</span>
                  {lineage?.source_packet?.originating_batch_id ? (
                    <Link
                      href={`/production/batches/${lineage.source_packet.originating_batch_id}`}
                      className="inline-flex items-center gap-1 font-mono text-blue-400 hover:text-blue-300 font-medium"
                    >
                      Batch #{lineage.source_packet.originating_batch_id}
                      <ExternalLink className="h-3 w-3" />
                    </Link>
                  ) : (
                    <span className="text-zinc-500">—</span>
                  )}
                </div>

                <div>
                  <span className="text-zinc-500 block">Product Lineage</span>
                  <span className="text-zinc-200 font-medium">{operation.source_product_name || "—"}</span>
                </div>

                <div className="col-span-2 text-[11px] text-zinc-500 italic border-t border-zinc-800/60 pt-2">
                  This reflects where this stock was originally manufactured, distinct from any destination fulfillment order.
                </div>
              </div>
            </div>

            {/* Card D: Destination Sales Order */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
              <div className="flex items-center gap-2 border-b border-zinc-800/80 pb-3 text-sm font-semibold text-zinc-200">
                <FileText className="h-4 w-4 text-purple-400" />
                Destination Sales Order
              </div>

              {operation.destination_sales_order_line ? (
                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div>
                    <span className="text-zinc-500 block">Order Number</span>
                    <span className="font-mono text-blue-400 font-semibold">
                      {operation.destination_order_number || "—"}
                    </span>
                  </div>

                  <div>
                    <span className="text-zinc-500 block">Sales Order Line ID</span>
                    <span className="font-mono text-zinc-200">
                      Line #{operation.destination_sales_order_line}
                    </span>
                  </div>

                  <div className="col-span-2">
                    <span className="text-zinc-500 block">Fulfillment Allocation</span>
                    <span className="text-zinc-300">
                      Reworked output will be reserved for this order line upon successful completion.
                    </span>
                  </div>
                </div>
              ) : (
                <div className="text-xs text-zinc-500 italic p-4 text-center border border-dashed border-zinc-800 rounded-lg">
                  No destination Sales Order Line assigned. Output packets will return to unreserved stock inventory.
                </div>
              )}
            </div>

            {/* Card E: Rework Job Card & Batch */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
              <div className="flex items-center gap-2 border-b border-zinc-800/80 pb-3 text-sm font-semibold text-zinc-200">
                <Factory className="h-4 w-4 text-amber-400" />
                Rework Job Card & Batch
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <span className="text-zinc-500 block">Rework Job Card</span>
                  {operation.rework_job_card ? (
                    <Link
                      href={`/production/job-cards/${operation.rework_job_card}`}
                      className="inline-flex items-center gap-1 font-mono text-blue-400 hover:text-blue-300 font-medium"
                    >
                      {operation.job_card_number || `JC #${operation.rework_job_card}`}
                      <ExternalLink className="h-3 w-3" />
                    </Link>
                  ) : (
                    <span className="text-zinc-500">—</span>
                  )}
                </div>

                <div>
                  <span className="text-zinc-500 block">Job Card Status</span>
                  <span className="font-mono text-zinc-300">
                    {lineage?.rework_job_card?.status || "—"}
                  </span>
                </div>

                <div>
                  <span className="text-zinc-500 block">Rework Batch</span>
                  {lineage?.rework_job_card?.batch_id ? (
                    <Link
                      href={`/production/batches/${lineage.rework_job_card.batch_id}`}
                      className="inline-flex items-center gap-1 font-mono text-blue-400 hover:text-blue-300 font-medium"
                    >
                      {lineage.rework_job_card.batch_number || `Batch #${lineage.rework_job_card.batch_id}`}
                      <ExternalLink className="h-3 w-3" />
                    </Link>
                  ) : (
                    <span className="text-zinc-500">—</span>
                  )}
                </div>

                <div>
                  <span className="text-zinc-500 block">Batch Actual Output</span>
                  <span className="font-mono text-zinc-200">
                    {lineage?.rework_job_card?.batch_actual_quantity !== null &&
                    lineage?.rework_job_card?.batch_actual_quantity !== undefined
                      ? `${lineage.rework_job_card.batch_actual_quantity.toLocaleString()} units`
                      : "Pending Shop Floor"}
                  </span>
                </div>
              </div>
            </div>

            {/* Card F: Rework QC (Reinspection) */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
              <div className="flex items-center gap-2 border-b border-zinc-800/80 pb-3 text-sm font-semibold text-zinc-200">
                <ShieldCheck className="h-4 w-4 text-emerald-400" />
                Rework QC (Reinspection)
              </div>

              <div className="space-y-3 text-xs">
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <span className="text-zinc-500 block">Reinspection ID</span>
                    {reinspection?.id ? (
                      <Link
                        href={`/inspection/${reinspection.id}`}
                        className="inline-flex items-center gap-1 font-mono text-blue-400 hover:text-blue-300 font-medium"
                      >
                        Inspection #{reinspection.id}
                        <ExternalLink className="h-3 w-3" />
                      </Link>
                    ) : (
                      <span className="text-zinc-500">Pending QC</span>
                    )}
                  </div>

                  <div>
                    <span className="text-zinc-500 block">Accepted Quantity</span>
                    <span className="font-mono text-emerald-400 font-semibold">
                      {acceptedQty !== null ? `${acceptedQty.toLocaleString()} units` : "—"}
                    </span>
                  </div>

                  <div>
                    <span className="text-zinc-500 block">Rejected Quantity</span>
                    <span className="font-mono text-rose-400 font-semibold">
                      {rejectedQty !== null ? `${rejectedQty.toLocaleString()} units` : "—"}
                    </span>
                  </div>

                  <div>
                    <span className="text-zinc-500 block">QC Status</span>
                    <span className="font-medium text-zinc-200">
                      {operation.status === "COMPLETED" ? (
                        <span className="text-emerald-400">Approved & Reconciled</span>
                      ) : operation.status === "REINSPECTION_PENDING" ? (
                        <span className="text-purple-400">Awaiting QC Inspection</span>
                      ) : (
                        <span className="text-zinc-500">Not Reached</span>
                      )}
                    </span>
                  </div>
                </div>

                {/* Conservation Balance Card */}
                <div className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-3 space-y-1.5">
                  <div className="flex items-center justify-between font-semibold text-zinc-300">
                    <span>Conservation Balance</span>
                    {isReconciled ? (
                      <span className="text-emerald-400 flex items-center gap-1 text-[11px]">
                        <CheckCircle2 className="h-3.5 w-3.5" /> Reconciled
                      </span>
                    ) : (
                      <span className="text-amber-400 flex items-center gap-1 text-[11px]">
                        <Clock className="h-3.5 w-3.5" /> Balance Pending
                      </span>
                    )}
                  </div>
                  <div className="font-mono text-[11px] text-zinc-400">
                    Input ({inputQty}) = Loss ({lossQty}) + Accepted ({acceptedQty !== null ? acceptedQty : "?"}) + Rejected ({rejectedQty !== null ? rejectedQty : "?"})
                  </div>
                  {totalAccounted !== null && (
                    <div className="text-[11px] text-zinc-400">
                      Total Accounted: <strong className="text-white font-mono">{totalAccounted}</strong> / {inputQty} units
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>

          {/* Card G: Scrap Logs */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-zinc-800/80 pb-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-zinc-200">
                <Trash2 className="h-4 w-4 text-rose-400" />
                Scrap Logs & Loss Accounting
              </div>
              <span className="text-xs text-zinc-500">
                {lineage?.scrap_logs?.length || 0} {(lineage?.scrap_logs?.length || 0) === 1 ? "record" : "records"}
              </span>
            </div>

            {(!lineage?.scrap_logs || lineage.scrap_logs.length === 0) ? (
              <div className="rounded-lg border border-zinc-800/80 bg-zinc-900/30 p-6 text-center text-zinc-500 text-xs">
                No scrap records logged for this rework operation.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-zinc-800 bg-zinc-900/60 text-zinc-400 font-semibold uppercase tracking-wider">
                    <tr>
                      <th className="px-3.5 py-2.5">Scrap Number</th>
                      <th className="px-3.5 py-2.5">Loss Category</th>
                      <th className="px-3.5 py-2.5 text-right">Quantity</th>
                      <th className="px-3.5 py-2.5 text-right">Weight (kg)</th>
                      <th className="px-3.5 py-2.5">Inspection Link</th>
                      <th className="px-3.5 py-2.5">Reason / Remarks</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-800/60 text-zinc-300">
                    {lineage.scrap_logs.map((s) => {
                      const isQcRejection = Boolean(s.inspection_id)
                      return (
                        <tr key={s.id} className="hover:bg-zinc-900/40 transition">
                          <td className="px-3.5 py-2.5 font-mono text-zinc-300">
                            {s.scrap_number || `SCR-${s.id}`}
                          </td>

                          <td className="px-3.5 py-2.5">
                            {isQcRejection ? (
                              <span className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-medium border border-rose-500/30 bg-rose-500/10 text-rose-400">
                                QC Rejection
                              </span>
                            ) : (
                              <span className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-medium border border-amber-500/30 bg-amber-500/10 text-amber-400">
                                Process Loss
                              </span>
                            )}
                          </td>

                          <td className="px-3.5 py-2.5 text-right font-mono font-semibold text-rose-400">
                            {s.quantity?.toLocaleString()} units
                          </td>

                          <td className="px-3.5 py-2.5 text-right font-mono text-zinc-400">
                            {s.weight_kg ? `${s.weight_kg} kg` : "—"}
                          </td>

                          <td className="px-3.5 py-2.5 font-mono">
                            {s.inspection_id ? (
                              <Link
                                href={`/inspection/${s.inspection_id}`}
                                className="text-blue-400 hover:text-blue-300 inline-flex items-center gap-1"
                              >
                                Inspection #{s.inspection_id}
                                <ExternalLink className="h-3 w-3" />
                              </Link>
                            ) : (
                              <span className="text-zinc-500">None (Shop-Floor Loss)</span>
                            )}
                          </td>

                          <td className="px-3.5 py-2.5 text-zinc-400">
                            {s.reason || "—"}
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Card H: Generated Output Packets */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-zinc-800/80 pb-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-zinc-200">
                <Boxes className="h-4 w-4 text-emerald-400" />
                Generated Output Packets
              </div>
              <span className="text-xs text-zinc-500">
                {lineage?.output_packets?.length || 0} {(lineage?.output_packets?.length || 0) === 1 ? "packet" : "packets"}
              </span>
            </div>

            {(!lineage?.output_packets || lineage.output_packets.length === 0) ? (
              <div className="rounded-lg border border-zinc-800/80 bg-zinc-900/30 p-6 text-center text-zinc-500 text-xs">
                No output packets generated yet. Output packets are generated upon QC completion.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-zinc-800 bg-zinc-900/60 text-zinc-400 font-semibold uppercase tracking-wider">
                    <tr>
                      <th className="px-3.5 py-2.5">Packet Number</th>
                      <th className="px-3.5 py-2.5 text-right">Units</th>
                      <th className="px-3.5 py-2.5">Status</th>
                      <th className="px-3.5 py-2.5">Allocation Type</th>
                      <th className="px-3.5 py-2.5">Reservation Status</th>
                      <th className="px-3.5 py-2.5">Originating Provenance</th>
                      <th className="px-3.5 py-2.5 text-right">Link</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-800/60 text-zinc-300">
                    {lineage.output_packets.map((pkt) => (
                      <tr key={pkt.id} className="hover:bg-zinc-900/40 transition">
                        <td className="px-3.5 py-2.5 font-mono font-semibold text-emerald-400">
                          {pkt.packet_number || `PKT-${pkt.id}`}
                        </td>

                        <td className="px-3.5 py-2.5 text-right font-mono font-semibold text-white">
                          {pkt.units_in_packet?.toLocaleString()} units
                        </td>

                        <td className="px-3.5 py-2.5 font-mono text-zinc-300">
                          {pkt.status}
                        </td>

                        <td className="px-3.5 py-2.5 font-mono text-zinc-400">
                          {pkt.allocation_type}
                        </td>

                        <td className="px-3.5 py-2.5 font-mono text-zinc-400">
                          {pkt.reservation_status}
                        </td>

                        <td className="px-3.5 py-2.5 text-zinc-400">
                          JC #{pkt.originating_job_card_id || "—"} / Batch #{pkt.originating_batch_id || "—"}
                        </td>

                        <td className="px-3.5 py-2.5 text-right font-mono">
                          <Link
                            href={`/packing/packets/${pkt.id}`}
                            className="inline-flex items-center gap-1 text-blue-400 hover:text-blue-300"
                          >
                            View
                            <ExternalLink className="h-3 w-3" />
                          </Link>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Card I: Stock Movement Audit History */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
            <div className="flex items-center justify-between border-b border-zinc-800/80 pb-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-zinc-200">
                <History className="h-4 w-4 text-blue-400" />
                Finished Stock Movement Audit Trail
              </div>
              <span className="text-xs text-zinc-500">
                {lineage?.movements?.length || 0} {(lineage?.movements?.length || 0) === 1 ? "record" : "records"}
              </span>
            </div>

            {(!lineage?.movements || lineage.movements.length === 0) ? (
              <div className="rounded-lg border border-zinc-800/80 bg-zinc-900/30 p-6 text-center text-zinc-500 text-xs">
                No stock movement events logged for this rework operation.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-zinc-800 bg-zinc-900/60 text-zinc-400 font-semibold uppercase tracking-wider">
                    <tr>
                      <th className="px-3.5 py-2.5">Date</th>
                      <th className="px-3.5 py-2.5">Movement Type</th>
                      <th className="px-3.5 py-2.5 text-right">Quantity</th>
                      <th className="px-3.5 py-2.5">Packet ID</th>
                      <th className="px-3.5 py-2.5">Audit Remarks</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-800/60 text-zinc-300">
                    {lineage.movements.map((m) => (
                      <tr key={m.id} className="hover:bg-zinc-900/40 transition">
                        <td className="px-3.5 py-2.5 font-mono text-zinc-400 whitespace-nowrap">
                          {m.date || "—"}
                        </td>

                        <td className="px-3.5 py-2.5 whitespace-nowrap">
                          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-medium border border-zinc-700 bg-zinc-900 text-zinc-200">
                            {m.movement_type}
                          </span>
                        </td>

                        <td className="px-3.5 py-2.5 text-right font-mono font-semibold text-white whitespace-nowrap">
                          {m.quantity?.toLocaleString()} units
                        </td>

                        <td className="px-3.5 py-2.5 font-mono text-zinc-400 whitespace-nowrap">
                          <Link
                            href={`/packing/packets/${m.packet_id}`}
                            className="text-blue-400 hover:text-blue-300"
                          >
                            Packet #{m.packet_id}
                          </Link>
                        </td>

                        <td className="px-3.5 py-2.5 text-zinc-300 max-w-md truncate" title={m.remarks}>
                          {m.remarks || "—"}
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

      {/* Record Process Loss Modal */}
      {isRecordLossModalOpen && operation && (
        <RecordProcessLossModal
          isOpen={isRecordLossModalOpen}
          onClose={() => setIsRecordLossModalOpen(false)}
          operation={operation}
          onLossRecorded={async () => {
            await loadData()
          }}
        />
      )}

      {/* Complete QC Modal */}
      {isCompleteQCModalOpen && operation && (
        <CompleteReworkQCModal
          isOpen={isCompleteQCModalOpen}
          onClose={() => setIsCompleteQCModalOpen(false)}
          operation={operation}
          onQCCompleted={async () => {
            await loadData()
          }}
        />
      )}

      {/* Cancel Rework Modal */}
      {isCancelModalOpen && operation && (
        <CancelReworkModal
          isOpen={isCancelModalOpen}
          onClose={() => setIsCancelModalOpen(false)}
          operation={operation}
          onCancelled={async () => {
            await loadData()
          }}
        />
      )}
    </div>
  )
}
