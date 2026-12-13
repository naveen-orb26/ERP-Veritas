"use client"

import { errorMessage } from "@/lib/error-message"

import React, { useEffect, useState, useMemo, useCallback } from "react"
import Link from "next/link"
import {
  Boxes,
  Search,
  CheckCircle2,
  Clock,
  PackageCheck,
  History,
  AlertCircle,
  ArrowRight,
  RefreshCw,
  Layers,
  Info,
} from "lucide-react"

import {
  FinishedStockPacket,
  getFinishedStock,
  classifyStockState,
} from "@/lib/api/stock-client"
import StockAllocationModal from "@/components/stock/stock-allocation-modal"
import ReservedStockPackingModal from "@/components/stock/reserved-stock-packing-modal"
import StockReworkInitiationModal from "@/components/stock/stock-rework-initiation-modal"

type TabKey = "available" | "reserved" | "packed" | "all"

export default function FinishedStockPage() {
  const [stockList, setStockList] = useState<FinishedStockPacket[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [activeTab, setActiveTab] = useState<TabKey>("available")
  const [searchQuery, setSearchQuery] = useState("")
  const [allocationPacket, setAllocationPacket] = useState<FinishedStockPacket | null>(null)
  const [packingPacket, setPackingPacket] = useState<FinishedStockPacket | null>(null)
  const [reworkPacket, setReworkPacket] = useState<FinishedStockPacket | null>(null)

  const fetchStockData = useCallback(async () => {
    try {
      const data = await getFinishedStock()
      setStockList(Array.isArray(data) ? data : [])
    } catch (err) {
      setError(errorMessage(err) || "Failed to load finished stock.")
    } finally {
      setLoading(false)
    }
  }, [])

  // Manual reloads show the spinner again; the first load starts in the loading state.
  const fetchStock = () => {
    setLoading(true)
    setError(null)
    return fetchStockData()
  }

  useEffect(() => {
    // Started after the render (not inside the effect body); cancelled on unmount.
    const timer = setTimeout(fetchStockData, 0)
    return () => clearTimeout(timer)
  }, [fetchStockData])

  // Classify each stock item with business semantics based on exposed listing fields
  const classifiedStock = useMemo(() => {
    return stockList.map((item) => {
      const classification = classifyStockState({
        status: item.status,
        allocation_type: item.allocation_type,
      })
      return {
        ...item,
        classification,
      }
    })
  }, [stockList])

  // Summary Metrics
  const metrics = useMemo(() => {
    let availableUnits = 0
    let availableCount = 0
    let reservedUnits = 0
    let reservedCount = 0
    let packedUnits = 0
    let packedCount = 0
    let otherCount = 0

    classifiedStock.forEach((item) => {
      const qty = item.quantity || 0
      if (item.classification.key === "AVAILABLE_STOCK") {
        availableUnits += qty
        availableCount += 1
      } else if (item.classification.key === "RESERVED_AWAITING_PACKING") {
        reservedUnits += qty
        reservedCount += 1
      } else if (item.classification.key === "PACKED_AWAITING_DISPATCH") {
        packedUnits += qty
        packedCount += 1
      } else {
        otherCount += 1
      }
    })

    return {
      totalPackets: stockList.length,
      availableUnits,
      availableCount,
      reservedUnits,
      reservedCount,
      packedUnits,
      packedCount,
      otherCount,
    }
  }, [classifiedStock, stockList.length])

  // Tab Filtering
  const tabFilteredStock = useMemo(() => {
    return classifiedStock.filter((item) => {
      if (activeTab === "available") {
        return item.status === "IN_STOCK" && item.allocation_type === "STOCK"
      }
      if (activeTab === "reserved") {
        return item.status === "RESERVED" && item.allocation_type === "STOCK"
      }
      if (activeTab === "packed") {
        return item.status === "RESERVED" && item.allocation_type === "ORDER"
      }
      // "all" includes everything (consumed, under_rework, unknown exceptions)
      return true
    })
  }, [classifiedStock, activeTab])

  // Search Filtering
  const searchFilteredStock = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    if (!q) return tabFilteredStock

    return tabFilteredStock.filter((item) => {
      const pktNo = item.packet_number?.toLowerCase() || ""
      const prodName = item.product_name?.toLowerCase() || ""
      const custName = item.customer_name?.toLowerCase() || ""
      return pktNo.includes(q) || prodName.includes(q) || custName.includes(q)
    })
  }, [tabFilteredStock, searchQuery])

  return (
    <div className="space-y-6 p-6 md:p-8 text-white max-w-7xl mx-auto">
      {/* Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between border-b border-zinc-800 pb-5">
        <div>
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-lime-400/10 border border-lime-400/20 text-lime-400">
              <Boxes className="h-5 w-5" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-white">
                Finished Stock Inventory
              </h1>
              <p className="text-sm text-zinc-400">
                Warehouse finished stock packets, order allocations, and inventory tracking.
              </p>
            </div>
          </div>
        </div>

        <button
          onClick={fetchStock}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3.5 py-2 text-xs font-medium text-zinc-300 hover:bg-zinc-800 hover:text-white transition active:scale-95 disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </button>
      </div>

      {/* Architecture Disclaimer / Information Notice */}
      <div className="rounded-xl border border-blue-500/20 bg-blue-500/5 p-3.5 text-xs text-blue-300 flex items-start gap-2.5">
        <Info className="h-4 w-4 shrink-0 text-blue-400 mt-0.5" />
        <div className="space-y-0.5">
          <span className="font-semibold text-blue-200">Stock Classification Notice:</span>
          <p className="text-blue-300/90 leading-relaxed">
            The listing reflects stock-record state (<code className="font-mono text-[11px] text-blue-200">status</code> and <code className="font-mono text-[11px] text-blue-200">allocation_type</code>). Comprehensive physical status (<code className="font-mono text-[11px] text-blue-200">Packet.status</code>) and reservation verification (<code className="font-mono text-[11px] text-blue-200">Packet.reservation_status</code>) are independently verified on each packet detail page.
          </p>
        </div>
      </div>

      {/* Summary KPI Cards */}
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <div className="flex items-center justify-between text-zinc-400">
            <span className="text-xs font-medium uppercase tracking-wider">Available Stock (Record)</span>
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-emerald-400">
            {metrics.availableUnits.toLocaleString()} <span className="text-xs font-normal text-zinc-400">units</span>
          </div>
          <div className="mt-1 text-xs text-zinc-500">
            {metrics.availableCount} {metrics.availableCount === 1 ? "packet" : "packets"} in stock (unreserved record)
          </div>
        </div>

        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <div className="flex items-center justify-between text-zinc-400">
            <span className="text-xs font-medium uppercase tracking-wider">Reserved Stock</span>
            <Clock className="h-4 w-4 text-purple-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-purple-400">
            {metrics.reservedUnits.toLocaleString()} <span className="text-xs font-normal text-zinc-400">units</span>
          </div>
          <div className="mt-1 text-xs text-zinc-500">
            {metrics.reservedCount} {metrics.reservedCount === 1 ? "packet" : "packets"} allocated, awaiting packing
          </div>
        </div>

        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <div className="flex items-center justify-between text-zinc-400">
            <span className="text-xs font-medium uppercase tracking-wider">Packed Stock</span>
            <PackageCheck className="h-4 w-4 text-cyan-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-cyan-400">
            {metrics.packedUnits.toLocaleString()} <span className="text-xs font-normal text-zinc-400">units</span>
          </div>
          <div className="mt-1 text-xs text-zinc-500">
            {metrics.packedCount} {metrics.packedCount === 1 ? "packet" : "packets"} packed, awaiting dispatch
          </div>
        </div>

        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <div className="flex items-center justify-between text-zinc-400">
            <span className="text-xs font-medium uppercase tracking-wider">Total Warehouse Records</span>
            <Layers className="h-4 w-4 text-zinc-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-zinc-200">
            {metrics.totalPackets} <span className="text-xs font-normal text-zinc-400">records</span>
          </div>
          <div className="mt-1 text-xs text-zinc-500">
            Includes active stock, rework, and historical consumption
          </div>
        </div>
      </div>

      {/* Navigation Tabs and Search Bar */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-zinc-800 bg-zinc-950 p-1 text-xs font-medium">
          <button
            onClick={() => setActiveTab("available")}
            className={`inline-flex items-center gap-2 rounded-md px-3 py-1.5 transition ${
              activeTab === "available"
                ? "bg-zinc-800 text-white shadow-sm font-semibold"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
            Available Stock
            <span className="rounded-full bg-zinc-800/80 px-1.5 py-0.2 text-[10px] text-emerald-400 border border-emerald-500/20 font-mono">
              {metrics.availableCount}
            </span>
          </button>

          <button
            onClick={() => setActiveTab("reserved")}
            className={`inline-flex items-center gap-2 rounded-md px-3 py-1.5 transition ${
              activeTab === "reserved"
                ? "bg-zinc-800 text-white shadow-sm font-semibold"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <Clock className="h-3.5 w-3.5 text-purple-400" />
            Reserved Stock
            <span className="rounded-full bg-zinc-800/80 px-1.5 py-0.2 text-[10px] text-purple-400 border border-purple-500/20 font-mono">
              {metrics.reservedCount}
            </span>
          </button>

          <button
            onClick={() => setActiveTab("packed")}
            className={`inline-flex items-center gap-2 rounded-md px-3 py-1.5 transition ${
              activeTab === "packed"
                ? "bg-zinc-800 text-white shadow-sm font-semibold"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <PackageCheck className="h-3.5 w-3.5 text-cyan-400" />
            Packed Stock
            <span className="rounded-full bg-zinc-800/80 px-1.5 py-0.2 text-[10px] text-cyan-400 border border-cyan-500/20 font-mono">
              {metrics.packedCount}
            </span>
          </button>

          <button
            onClick={() => setActiveTab("all")}
            className={`inline-flex items-center gap-2 rounded-md px-3 py-1.5 transition ${
              activeTab === "all"
                ? "bg-zinc-800 text-white shadow-sm font-semibold"
                : "text-zinc-400 hover:text-white"
            }`}
          >
            <History className="h-3.5 w-3.5 text-zinc-400" />
            All / History
            <span className="rounded-full bg-zinc-800/80 px-1.5 py-0.2 text-[10px] text-zinc-300 font-mono">
              {stockList.length}
            </span>
          </button>
        </div>

        {/* Search */}
        <div className="relative w-full sm:w-72">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-zinc-500" />
          <input
            type="text"
            placeholder="Search packet, product, customer..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full rounded-lg border border-zinc-800 bg-zinc-900/80 pl-9 pr-3.5 py-1.5 text-xs text-white placeholder-zinc-500 focus:border-zinc-700 focus:outline-none focus:ring-1 focus:ring-zinc-700"
          />
        </div>
      </div>

      {/* Error Banner */}
      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/10 p-4 text-sm text-red-400 flex items-start gap-3">
          <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
          <div>
            <p className="font-medium">Failed to retrieve finished stock records</p>
            <p className="mt-1 text-xs opacity-80">{error}</p>
          </div>
        </div>
      )}

      {/* Loading Skeleton */}
      {loading && (
        <div className="rounded-xl border border-zinc-800 bg-zinc-950 p-6 space-y-4">
          <div className="h-6 bg-zinc-900 rounded w-1/4 animate-pulse" />
          <div className="space-y-3">
            {[1, 2, 3, 4, 5].map((i) => (
              <div key={i} className="h-12 bg-zinc-900/60 rounded animate-pulse" />
            ))}
          </div>
        </div>
      )}

      {/* Stock Table */}
      {!loading && !error && (
        <div className="overflow-hidden rounded-xl border border-zinc-800 bg-zinc-950">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-zinc-800 bg-zinc-900/80 text-zinc-400 uppercase tracking-wider font-semibold">
                <tr>
                  <th className="px-4 py-3.5">Packet Number</th>
                  <th className="px-4 py-3.5">Product Name</th>
                  <th className="px-4 py-3.5 text-right">Quantity</th>
                  <th className="px-4 py-3.5">Grade</th>
                  <th className="px-4 py-3.5">Customer</th>
                  <th className="px-4 py-3.5" title="Classified from FinishedStockPacket status and allocation_type">
                    Stock-Record Classification
                  </th>
                  <th className="px-4 py-3.5">Stock Record Status</th>
                  <th className="px-4 py-3.5">Allocation Type</th>
                  <th className="px-4 py-3.5">Added Date</th>
                  <th className="px-4 py-3.5 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/80 text-zinc-300">
                {searchFilteredStock.length === 0 ? (
                  <tr>
                    <td colSpan={10} className="p-12 text-center text-zinc-500">
                      <Boxes className="mx-auto h-8 w-8 text-zinc-600 mb-2" />
                      <p className="font-medium text-zinc-400">No stock records found</p>
                      <p className="mt-1 text-xs text-zinc-600">
                        {searchQuery
                          ? `No items match query "${searchQuery}" in this view.`
                          : activeTab === "available"
                          ? "There are currently no packets with IN_STOCK & STOCK allocation in the database."
                          : activeTab === "reserved"
                          ? "No packets are currently reserved awaiting packing."
                          : activeTab === "packed"
                          ? "No packets are currently packed awaiting dispatch."
                          : "No finished stock records recorded in the system."}
                      </p>
                    </td>
                  </tr>
                ) : (
                  searchFilteredStock.map((item) => {
                    const c = item.classification
                    return (
                      <tr
                        key={item.id}
                        className="hover:bg-zinc-900/40 transition group"
                      >
                        <td className="px-4 py-3.5 font-mono font-medium text-white whitespace-nowrap">
                          <Link
                            href={`/stock/${item.id}`}
                            className="hover:text-lime-400 transition flex items-center gap-1.5"
                          >
                            {item.packet_number}
                          </Link>
                        </td>

                        <td className="px-4 py-3.5 font-medium text-zinc-200">
                          {item.product_name}
                        </td>

                        <td className="px-4 py-3.5 text-right font-mono font-semibold text-white whitespace-nowrap">
                          {item.quantity?.toLocaleString()}{" "}
                          <span className="text-[10px] text-zinc-500 font-normal">units</span>
                        </td>

                        <td className="px-4 py-3.5 whitespace-nowrap">
                          <span className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-medium border border-zinc-700 bg-zinc-900 text-zinc-300">
                            {item.quality_grade || "FIRST_QUALITY"}
                          </span>
                        </td>

                        <td className="px-4 py-3.5 text-zinc-400 whitespace-nowrap">
                          {item.customer_name || "—"}
                        </td>

                        {/* Stock-Record Classification */}
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          <span
                            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] font-medium ${c.badgeClass}`}
                            title={c.description}
                          >
                            <span className={`h-1.5 w-1.5 rounded-full ${c.dotClass}`} />
                            {c.label}
                          </span>
                        </td>

                        {/* Raw Stock Record Status */}
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          <span className="font-mono text-[11px] text-zinc-400">
                            {item.status}
                          </span>
                        </td>

                        {/* Raw Allocation Type */}
                        <td className="px-4 py-3.5 whitespace-nowrap">
                          <span className="font-mono text-[11px] text-zinc-400">
                            {item.allocation_type}
                          </span>
                        </td>

                        <td className="px-4 py-3.5 text-zinc-500 whitespace-nowrap">
                          {item.added_to_stock_date || "—"}
                        </td>

                        <td className="px-4 py-3.5 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-3">
                            {item.status === "IN_STOCK" && item.allocation_type === "STOCK" && (item.quantity || 0) > 0 && (
                              <>
                                <button
                                  type="button"
                                  onClick={() => setAllocationPacket(item)}
                                  className="inline-flex items-center gap-1 text-xs font-semibold text-purple-400 hover:text-purple-300 transition"
                                >
                                  Allocate
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setReworkPacket(item)}
                                  className="inline-flex items-center gap-1 text-xs font-semibold text-amber-400 hover:text-amber-300 transition"
                                >
                                  Rework
                                </button>
                              </>
                            )}
                            {item.status === "RESERVED" && item.allocation_type === "STOCK" && (item.quantity || 0) > 0 && (
                              <button
                                type="button"
                                onClick={() => setPackingPacket(item)}
                                className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-400 hover:text-emerald-300 transition"
                              >
                                Pack
                              </button>
                            )}
                            <Link
                              href={`/stock/${item.id}`}
                              className="inline-flex items-center gap-1 text-xs font-medium text-blue-400 hover:text-blue-300 transition"
                            >
                              Details
                              <ArrowRight className="h-3 w-3" />
                            </Link>
                          </div>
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

      {/* Stock Allocation Modal */}
      {allocationPacket && (
        <StockAllocationModal
          isOpen={Boolean(allocationPacket)}
          onClose={() => setAllocationPacket(null)}
          stockPacket={allocationPacket}
          onAllocated={() => {
            fetchStock()
          }}
        />
      )}

      {/* Reserved Stock Packing Modal */}
      {packingPacket && (
        <ReservedStockPackingModal
          isOpen={Boolean(packingPacket)}
          onClose={() => setPackingPacket(null)}
          stockPacket={packingPacket}
          onPacked={() => {
            fetchStock()
          }}
        />
      )}

      {/* Stock Rework Initiation Modal */}
      {reworkPacket && (
        <StockReworkInitiationModal
          isOpen={Boolean(reworkPacket)}
          onClose={() => setReworkPacket(null)}
          stockPacket={reworkPacket}
          onReworkInitiated={() => {
            fetchStock()
          }}
        />
      )}
    </div>
  )
}
