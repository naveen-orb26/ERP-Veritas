"use client"

import { errorMessage } from "@/lib/error-message"

import React, { useEffect, useState, useMemo, useCallback } from "react"
import Link from "next/link"
import {
  Wrench,
  Search,
  CheckCircle2,
  Clock,
  ArrowRight,
  RefreshCw,
  AlertCircle,
  Package,
  Layers,
  ArrowLeft,
  XCircle,
  SlidersHorizontal,
} from "lucide-react"

import {
  StockReworkOperation,
  getReworkOperations,
  getReworkStatusBadge,
} from "@/lib/api/rework-client"

type TabKey = "all" | "initiated" | "pending_qc" | "completed" | "cancelled"

export default function StockReworkListingPage() {
  const [operations, setOperations] = useState<StockReworkOperation[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [activeTab, setActiveTab] = useState<TabKey>("all")
  const [searchQuery, setSearchQuery] = useState("")

  const fetchOperationsData = useCallback(async () => {
    try {
      const data = await getReworkOperations()
      setOperations(Array.isArray(data) ? data : [])
    } catch (err) {
      setError(errorMessage(err) || "Failed to load stock rework operations.")
    } finally {
      setLoading(false)
    }
  }, [])

  // Manual reloads show the spinner again; the first load starts in the loading state.
  const fetchOperations = () => {
    setLoading(true)
    setError(null)
    return fetchOperationsData()
  }

  useEffect(() => {
    // Started after the render (not inside the effect body); cancelled on unmount.
    const timer = setTimeout(fetchOperationsData, 0)
    return () => clearTimeout(timer)
  }, [fetchOperationsData])

  // Metrics
  const metrics = useMemo(() => {
    let initiated = 0
    let inProgress = 0
    let pendingQc = 0
    let completed = 0
    let cancelled = 0
    let totalInputQty = 0
    let totalOutputQty = 0

    operations.forEach((op) => {
      totalInputQty += op.input_quantity || 0
      totalOutputQty += op.output_quantity || 0

      if (op.status === "INITIATED") initiated++
      else if (op.status === "IN_PROGRESS") inProgress++
      else if (op.status === "REINSPECTION_PENDING") pendingQc++
      else if (op.status === "COMPLETED") completed++
      else if (op.status === "CANCELLED") cancelled++
    })

    return {
      total: operations.length,
      active: initiated + inProgress,
      pendingQc,
      completed,
      cancelled,
      totalInputQty,
      totalOutputQty,
    }
  }, [operations])

  // Filtered operations (client-side filtering explicit)
  const filteredOperations = useMemo(() => {
    return operations.filter((op) => {
      // Tab filter
      if (activeTab === "initiated" && op.status !== "INITIATED" && op.status !== "IN_PROGRESS") {
        return false
      }
      if (activeTab === "pending_qc" && op.status !== "REINSPECTION_PENDING") {
        return false
      }
      if (activeTab === "completed" && op.status !== "COMPLETED") {
        return false
      }
      if (activeTab === "cancelled" && op.status !== "CANCELLED") {
        return false
      }

      // Search query
      if (searchQuery.trim()) {
        const query = searchQuery.toLowerCase().trim()
        const matchesReworkNum = op.rework_number?.toLowerCase().includes(query)
        const matchesPktNum = op.source_packet_number?.toLowerCase().includes(query)
        const matchesProduct =
          op.source_product_name?.toLowerCase().includes(query) ||
          op.target_product_name?.toLowerCase().includes(query)
        const matchesOrder = op.destination_order_number?.toLowerCase().includes(query)
        const matchesJobCard = op.job_card_number?.toLowerCase().includes(query)
        const matchesReason = op.reason?.toLowerCase().includes(query)
        const matchesId = String(op.id).includes(query)

        if (
          !matchesReworkNum &&
          !matchesPktNum &&
          !matchesProduct &&
          !matchesOrder &&
          !matchesJobCard &&
          !matchesReason &&
          !matchesId
        ) {
          return false
        }
      }

      return true
    })
  }, [operations, activeTab, searchQuery])

  return (
    <div className="space-y-6 p-6 md:p-8 text-white max-w-7xl mx-auto">
      {/* Top Navigation Row */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-zinc-800 pb-4">
        <div className="flex items-center gap-3">
          <Link
            href="/stock"
            className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-400 hover:text-white transition"
          >
            <ArrowLeft className="h-4 w-4" />
            Finished Stock
          </Link>
          <span className="text-zinc-600">/</span>
          <span className="text-xs text-zinc-300 font-medium">Rework Operations</span>
        </div>

        <button
          onClick={fetchOperations}
          disabled={loading}
          className="inline-flex items-center gap-1.5 self-start sm:self-auto rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs text-zinc-300 hover:bg-zinc-800 transition disabled:opacity-50"
        >
          <RefreshCw className={`h-3 w-3 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {/* Header Banner */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-400">
              <Wrench className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-white">
                Stock Rework Operations
              </h1>
              <p className="text-sm text-zinc-400">
                Track finished stock rework lifecycle, process-loss accounting, and QC reinspection.
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Metrics Row */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        {/* Total Operations */}
        <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-4 space-y-1">
          <div className="flex items-center justify-between text-zinc-400 text-xs">
            <span>Total Operations</span>
            <Layers className="h-4 w-4 text-zinc-500" />
          </div>
          <div className="text-2xl font-bold font-mono text-white">
            {metrics.total}
          </div>
          <div className="text-[11px] text-zinc-500">
            {metrics.totalInputQty.toLocaleString()} units submitted
          </div>
        </div>

        {/* Active / In Progress */}
        <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-4 space-y-1">
          <div className="flex items-center justify-between text-zinc-400 text-xs">
            <span>Active Processing</span>
            <Clock className="h-4 w-4 text-amber-400" />
          </div>
          <div className="text-2xl font-bold font-mono text-amber-400">
            {metrics.active}
          </div>
          <div className="text-[11px] text-zinc-500">
            Initiated or on shop floor
          </div>
        </div>

        {/* Pending Reinspection */}
        <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-4 space-y-1">
          <div className="flex items-center justify-between text-zinc-400 text-xs">
            <span>Pending Reinspection</span>
            <SlidersHorizontal className="h-4 w-4 text-purple-400" />
          </div>
          <div className="text-2xl font-bold font-mono text-purple-400">
            {metrics.pendingQc}
          </div>
          <div className="text-[11px] text-zinc-500">
            Process loss recorded; awaiting QC
          </div>
        </div>

        {/* Completed */}
        <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-4 space-y-1">
          <div className="flex items-center justify-between text-zinc-400 text-xs">
            <span>Completed</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="text-2xl font-bold font-mono text-emerald-400">
            {metrics.completed}
          </div>
          <div className="text-[11px] text-zinc-500">
            Stock generated & reconciled
          </div>
        </div>
      </div>

      {/* Tabs and Search Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-zinc-800 pb-3">
        {/* Filter Tabs */}
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setActiveTab("all")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${
              activeTab === "all"
                ? "bg-zinc-800 text-white font-semibold"
                : "text-zinc-400 hover:text-white hover:bg-zinc-900"
            }`}
          >
            All Operations ({operations.length})
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("initiated")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${
              activeTab === "initiated"
                ? "bg-amber-500/20 text-amber-300 font-semibold border border-amber-500/30"
                : "text-zinc-400 hover:text-white hover:bg-zinc-900"
            }`}
          >
            Initiated / Processing ({metrics.active})
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("pending_qc")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${
              activeTab === "pending_qc"
                ? "bg-purple-500/20 text-purple-300 font-semibold border border-purple-500/30"
                : "text-zinc-400 hover:text-white hover:bg-zinc-900"
            }`}
          >
            Pending QC ({metrics.pendingQc})
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("completed")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${
              activeTab === "completed"
                ? "bg-emerald-500/20 text-emerald-300 font-semibold border border-emerald-500/30"
                : "text-zinc-400 hover:text-white hover:bg-zinc-900"
            }`}
          >
            Completed ({metrics.completed})
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("cancelled")}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium transition ${
              activeTab === "cancelled"
                ? "bg-rose-500/20 text-rose-300 font-semibold border border-rose-500/30"
                : "text-zinc-400 hover:text-white hover:bg-zinc-900"
            }`}
          >
            Cancelled ({metrics.cancelled})
          </button>
        </div>

        {/* Search Input */}
        <div className="relative w-full sm:w-72">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-zinc-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search rework #, packet #, order..."
            className="w-full rounded-lg border border-zinc-800 bg-zinc-950 pl-9 pr-3 py-1.5 text-xs text-white placeholder-zinc-500 focus:border-amber-500 focus:outline-none transition"
          />
        </div>
      </div>

      {/* Error State */}
      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-5 text-sm text-red-400 flex items-start gap-3">
          <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
          <div>
            <h2 className="font-semibold">Unable to load stock rework operations</h2>
            <p className="mt-1 text-xs opacity-90">{error}</p>
            <button
              onClick={fetchOperations}
              className="mt-3 text-xs underline hover:no-underline font-medium text-red-300"
            >
              Retry
            </button>
          </div>
        </div>
      )}

      {/* Loading Skeleton */}
      {loading && (
        <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4 animate-pulse">
          <div className="h-6 bg-zinc-900 rounded w-1/4" />
          <div className="h-10 bg-zinc-900 rounded w-full" />
          <div className="h-10 bg-zinc-900 rounded w-full" />
          <div className="h-10 bg-zinc-900 rounded w-full" />
        </div>
      )}

      {/* Listing Content */}
      {!loading && !error && (
        <div className="rounded-xl border border-zinc-800 bg-zinc-950 overflow-hidden shadow-sm">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-zinc-800 bg-zinc-900/60 text-zinc-400 font-semibold uppercase tracking-wider">
                <tr>
                  <th className="px-4 py-3">Rework Operation</th>
                  <th className="px-4 py-3">Source Packet</th>
                  <th className="px-4 py-3">Product</th>
                  <th className="px-4 py-3 text-right">Input Qty</th>
                  <th className="px-4 py-3 text-right">Process Loss</th>
                  <th className="px-4 py-3 text-right">Output Qty</th>
                  <th className="px-4 py-3">Destination Order</th>
                  <th className="px-4 py-3">Job Card</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Created</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>

              <tbody className="divide-y divide-zinc-800/60 text-zinc-300">
                {filteredOperations.length === 0 ? (
                  <tr>
                    <td colSpan={11} className="p-8 text-center text-zinc-500">
                      <Wrench className="mx-auto h-8 w-8 text-zinc-600 mb-2" />
                      <p className="font-medium text-zinc-400">No rework operations found</p>
                      <p className="mt-1 text-xs text-zinc-600">
                        {searchQuery
                          ? `No operations matching "${searchQuery}".`
                          : "No rework operations match the selected status filter."}
                      </p>
                    </td>
                  </tr>
                ) : (
                  filteredOperations.map((op) => {
                    const statusBadge = getReworkStatusBadge(op.status)
                    const formattedDate = op.created_at
                      ? new Date(op.created_at).toLocaleDateString()
                      : "—"

                    return (
                      <tr key={op.id} className="hover:bg-zinc-900/40 transition">
                        {/* Rework Operation Number */}
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          <Link
                            href={`/stock/rework/${op.id}`}
                            className="font-mono font-semibold text-amber-400 hover:text-amber-300 transition"
                          >
                            {op.rework_number || `RWK #${op.id}`}
                          </Link>
                          <div className="text-[10px] text-zinc-500 font-mono">
                            ID: #{op.id}
                          </div>
                        </td>

                        {/* Source Packet */}
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          <Link
                            href={`/packing/packets/${op.source_packet}`}
                            className="font-mono text-zinc-200 hover:text-white transition"
                          >
                            {op.source_packet_number || `PKT #${op.source_packet}`}
                          </Link>
                          <div className="text-[10px] text-zinc-500 font-mono">
                            Packet ID: #{op.source_packet}
                          </div>
                        </td>

                        {/* Product / Target */}
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          <div className="font-medium text-white max-w-[180px] truncate" title={op.target_product_name || op.source_product_name}>
                            {op.target_product_name || op.source_product_name || "—"}
                          </div>
                          {op.target_product_name &&
                            op.source_product_name &&
                            op.target_product_name !== op.source_product_name && (
                              <div className="text-[10px] text-zinc-500 truncate" title={`Original: ${op.source_product_name}`}>
                                Orig: {op.source_product_name}
                              </div>
                            )}
                        </td>

                        {/* Input Qty */}
                        <td className="px-4 py-3.5 text-right font-mono font-semibold text-white whitespace-nowrap">
                          {op.input_quantity?.toLocaleString()}{" "}
                          <span className="text-[10px] font-normal text-zinc-500">units</span>
                        </td>

                        {/* Process Loss Qty */}
                        <td className="px-4 py-3.5 text-right font-mono whitespace-nowrap">
                          {op.loss_quantity > 0 ? (
                            <span className="text-rose-400 font-semibold">
                              {op.loss_quantity?.toLocaleString()}{" "}
                              <span className="text-[10px] font-normal text-zinc-500">units</span>
                            </span>
                          ) : (
                            <span className="text-zinc-500">0</span>
                          )}
                        </td>

                        {/* Output Qty */}
                        <td className="px-4 py-3.5 text-right font-mono whitespace-nowrap">
                          {op.output_quantity > 0 ? (
                            <span className="text-emerald-400 font-semibold">
                              {op.output_quantity?.toLocaleString()}{" "}
                              <span className="text-[10px] font-normal text-zinc-500">units</span>
                            </span>
                          ) : (
                            <span className="text-zinc-500">—</span>
                          )}
                        </td>

                        {/* Destination Sales Order */}
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          {op.destination_order_number ? (
                            <div>
                              <span className="font-mono text-blue-400 font-medium">
                                {op.destination_order_number}
                              </span>
                              <div className="text-[10px] text-zinc-500">
                                Line #{op.destination_sales_order_line}
                              </div>
                            </div>
                          ) : (
                            <span className="text-zinc-500">—</span>
                          )}
                        </td>

                        {/* Rework Job Card */}
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          {op.job_card_number ? (
                            <Link
                              href={`/production/job-cards/${op.rework_job_card}`}
                              className="font-mono text-zinc-300 hover:text-white transition"
                            >
                              {op.job_card_number}
                            </Link>
                          ) : (
                            <span className="text-zinc-500">—</span>
                          )}
                        </td>

                        {/* Status */}
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          <span
                            className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-medium ${statusBadge.badgeClass}`}
                            title={statusBadge.description}
                          >
                            <span className={`h-1.5 w-1.5 rounded-full ${statusBadge.dotClass}`} />
                            {statusBadge.label}
                          </span>
                        </td>

                        {/* Created Date */}
                        <td className="px-4 py-3.5 text-zinc-400 whitespace-nowrap font-mono text-[11px]">
                          {formattedDate}
                        </td>

                        {/* Actions */}
                        <td className="px-4 py-3.5 text-right whitespace-nowrap">
                          <Link
                            href={`/stock/rework/${op.id}`}
                            className="inline-flex items-center gap-1 text-xs font-medium text-amber-400 hover:text-amber-300 transition"
                          >
                            Details
                            <ArrowRight className="h-3 w-3" />
                          </Link>
                        </td>
                      </tr>
                    )
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
