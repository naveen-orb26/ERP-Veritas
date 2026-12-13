"use client"

import type { ReactNode } from "react"
import type { DispatchPreviewSerializer, SalesOrderListSerializer } from "@/lib/api/generated-types"

import {
  useEffect,
  useMemo,
  useState,
} from "react"
import {
  useRouter,
} from "next/navigation"
import Link from "next/link"
import {
  createDispatch,
  extractErrorMessage,
} from "@/lib/api/dispatch-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

interface Props {
  salesOrders: SalesOrderListSerializer[]
  initialSalesOrderId: number | null
}

export default function DispatchForm({
  salesOrders,
  initialSalesOrderId,
}: Props) {
  const router = useRouter()

  const [selectedOrder, setSelectedOrder] = useState<number | null>(
    initialSalesOrderId
  )
  const [preview, setPreview] = useState<DispatchPreviewSerializer | null>(null)
  const [loading, setLoading] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState("")

  const [deliveryPartner, setDeliveryPartner] = useState("")
  const [vehicleNumber, setVehicleNumber] = useState("")
  const [awb, setAwb] = useState("")
  const [dispatchDate, setDispatchDate] = useState(
    new Date().toISOString().substring(0, 10)
  )
  const [remarks, setRemarks] = useState("")
  const [quantities, setQuantities] = useState<Record<number, number>>({})

  useEffect(() => {
    // Deferred so no state is set synchronously in the effect; cancelled if deps change.
    const timer = setTimeout(() => {
      if (!selectedOrder) {
        setPreview(null)
        return
      }
  
      async function load() {
        setLoading(true)
        setError("")
  
        try {
          const response = await fetch(
            `${API_BASE_URL}/api/sales-orders/${selectedOrder}/dispatch-preview/`,
            {
              credentials: "include",
            }
          )
  
          if (!response.ok) {
            const errData = await response.json().catch(() => null)
            throw new Error(
              extractErrorMessage(errData) || "Failed to load dispatch preview."
            )
          }
  
          const data: DispatchPreviewSerializer = await response.json()
          setPreview(data)
  
          const values: Record<number, number> = {}
          data.lines.forEach((line) => {
            values[line.id] = 0
          })
          setQuantities(values)
        } catch (err) {
          setError(extractErrorMessage(err))
        } finally {
          setLoading(false)
        }
      }
  
      load()
      }, 0)
    return () => clearTimeout(timer)
  }, [selectedOrder])

  const totalQuantity = useMemo(() => {
    return Object.values(quantities).reduce((a, b) => a + b, 0)
  }, [quantities])

  function handleFillAllAvailable() {
    if (!preview?.lines) return
    const updated = { ...quantities }
    preview.lines.forEach((line) => {
      const maxDispatchable = Math.max(
        0,
        Math.min(
          Number(line.remaining_to_dispatch) || 0,
          Number(line.available_packed_quantity ?? line.packed_quantity) || 0
        )
      )
      updated[line.id] = maxDispatchable
    })
    setQuantities(updated)
  }

  function handleResetQuantities() {
    if (!preview?.lines) return
    const updated = { ...quantities }
    preview.lines.forEach((line) => {
      updated[line.id] = 0
    })
    setQuantities(updated)
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!preview) return

    setSubmitting(true)
    setError("")

    try {
      const itemsToDispatch = preview.lines
        .filter((line) => (quantities[line.id] || 0) > 0)
        .map((line) => ({
          sales_order_line: line.id,
          dispatched_quantity: quantities[line.id],
        }))

      if (itemsToDispatch.length === 0) {
        throw new Error("Please specify at least one item quantity to dispatch.")
      }

      const payload = {
        sales_order: preview.id,
        delivery_partner: deliveryPartner.trim() || undefined,
        vehicle_number: vehicleNumber.trim() || undefined,
        awb_number: awb.trim() || undefined,
        dispatch_date: dispatchDate,
        remarks: remarks.trim() || undefined,
        items: itemsToDispatch,
      }

      const dispatch = await createDispatch(payload)
      router.push(`/dispatch/${dispatch.id}`)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="space-y-8 p-8 text-white">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-white">
            Prepare New Dispatch Shipment
          </h1>
          <p className="mt-1 text-sm text-zinc-400">
            Allocate packed warehouse stock to a new outbound dispatch shipment.
          </p>
        </div>

        <Link
          href="/dispatch"
          className="inline-flex items-center text-sm text-blue-400 hover:text-blue-300"
        >
          ← Back to Dispatches
        </Link>
      </div>

      {error && (
        <div className="rounded-xl border border-red-800 bg-red-950/60 p-4 text-sm text-red-200">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-red-800 text-xs font-bold">
                !
              </span>
              <p>{error}</p>
            </div>
            <button
              type="button"
              onClick={() => setError("")}
              className="text-xs text-red-400 hover:text-white"
            >
              ✕ Dismiss
            </button>
          </div>
        </div>
      )}

      {/* STRATEGY GUIDANCE BANNER */}
      <div className="rounded-xl border border-blue-900/40 bg-zinc-900/90 p-5">
        <h3 className="text-sm font-semibold text-blue-300">
          Fulfilment Strategies Supported (Decoupled from Shortage Recovery)
        </h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 text-xs text-zinc-400">
          <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
            <p className="font-semibold text-zinc-200">Strategy A: Partial Dispatch</p>
            <p className="mt-1 leading-relaxed text-zinc-400">
              Dispatch whatever quantity is packed and available today. Remaining order quantities remain active in production and can be dispatched later without closing the order.
            </p>
          </div>
          <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3">
            <p className="font-semibold text-zinc-200">Strategy B: Hold &amp; Complete</p>
            <p className="mt-1 leading-relaxed text-zinc-400">
              Hold the shipment until production completes all items to 100%, then create a single consolidated full-order dispatch.
            </p>
          </div>
        </div>
      </div>

      <form onSubmit={handleSubmit} className="space-y-8">
        {/* ORDER SELECTOR */}
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-6">
          <label className="mb-2 block text-sm font-medium text-zinc-300">
            Select Approved Sales Order
          </label>
          <select
            value={selectedOrder ?? ""}
            onChange={(e) =>
              setSelectedOrder(e.target.value ? Number(e.target.value) : null)
            }
            className="w-full rounded-lg border border-zinc-700 bg-zinc-950 p-3 text-sm text-white focus:border-blue-500 focus:outline-none"
          >
            <option value="">-- Choose an order with packed stock --</option>
            {salesOrders.map((order) => (
              <option key={order.id} value={order.id}>
                {order.order_number} — {order.customer_name} ({order.status})
              </option>
            ))}
          </select>
        </div>

        {loading && (
          <div className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-8 text-center text-zinc-400">
            <p>Loading eligible line items and packed stock availability...</p>
          </div>
        )}

        {preview && (
          <>
            {/* ORDER & LOGISTICS INFO */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-6 space-y-6">
              <h2 className="text-lg font-semibold text-white">Logistics Details</h2>

              <div className="grid gap-4 md:grid-cols-2">
                <InfoCard label="Sales Order Number" value={preview.order_number} />
                <InfoCard label="Customer" value={preview.customer_name} />
              </div>

              <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
                <div>
                  <label className="mb-2 block text-xs font-medium text-zinc-400">
                    Delivery Partner / Carrier
                  </label>
                  <input
                    placeholder="e.g. Blue Dart, Porter, Self"
                    value={deliveryPartner}
                    onChange={(e) => setDeliveryPartner(e.target.value)}
                    className="w-full rounded-lg border border-zinc-700 bg-zinc-950 p-3 text-sm text-white focus:border-blue-500 focus:outline-none"
                  />
                </div>

                <div>
                  <label className="mb-2 block text-xs font-medium text-zinc-400">
                    Vehicle Number
                  </label>
                  <input
                    placeholder="e.g. MH 04 AB 1234"
                    value={vehicleNumber}
                    onChange={(e) => setVehicleNumber(e.target.value)}
                    className="w-full rounded-lg border border-zinc-700 bg-zinc-950 p-3 text-sm text-white focus:border-blue-500 focus:outline-none"
                  />
                </div>

                <div>
                  <label className="mb-2 block text-xs font-medium text-zinc-400">
                    AWB / Tracking Number
                  </label>
                  <input
                    placeholder="e.g. AWB-998822"
                    value={awb}
                    onChange={(e) => setAwb(e.target.value)}
                    className="w-full rounded-lg border border-zinc-700 bg-zinc-950 p-3 text-sm text-white focus:border-blue-500 focus:outline-none"
                  />
                </div>

                <div>
                  <label className="mb-2 block text-xs font-medium text-zinc-400">
                    Dispatch Date
                  </label>
                  <input
                    type="date"
                    required
                    value={dispatchDate}
                    onChange={(e) => setDispatchDate(e.target.value)}
                    className="w-full rounded-lg border border-zinc-700 bg-zinc-950 p-3 text-sm text-white focus:border-blue-500 focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="mb-2 block text-xs font-medium text-zinc-400">
                  Dispatch Remarks
                </label>
                <textarea
                  rows={2}
                  placeholder="Gate pass notes, dispatch instructions..."
                  value={remarks}
                  onChange={(e) => setRemarks(e.target.value)}
                  className="w-full rounded-lg border border-zinc-700 bg-zinc-950 p-3 text-sm text-white focus:border-blue-500 focus:outline-none"
                />
              </div>
            </div>

            {/* LINE ITEMS ALLOCATION */}
            <div className="space-y-4">
              <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <h2 className="text-xl font-bold text-white">
                    Line Item Stock Allocation
                  </h2>
                  <p className="text-xs text-zinc-400">
                    Enter quantities to dispatch from currently available packed units.
                  </p>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handleFillAllAvailable}
                    className="rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-xs font-medium text-blue-400 hover:bg-zinc-700 hover:text-blue-300"
                  >
                    Fill All Available
                  </button>
                  <button
                    type="button"
                    onClick={handleResetQuantities}
                    className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-400 hover:text-white"
                  >
                    Reset
                  </button>
                </div>
              </div>

              <div className="space-y-4">
                {preview.lines.map((line) => {
                  const availablePacked = Number(
                    line.available_packed_quantity ?? line.packed_quantity ?? 0
                  )
                  const remainingToDispatch = Number(
                    line.remaining_to_dispatch ?? line.ordered_quantity ?? 0
                  )
                  const maxDispatchable = Math.max(
                    0,
                    Math.min(remainingToDispatch, availablePacked)
                  )
                  const currentQty = quantities[line.id] || 0

                  return (
                    <div
                      key={line.id}
                      className="rounded-xl border border-zinc-800 bg-zinc-900 p-5 transition hover:border-zinc-700"
                    >
                      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
                        <InfoCard label="Product" value={line.product_name} />
                        <InfoCard label="SR Code" value={line.sr_number || "-"} />
                        <InfoCard
                          label="Ordered"
                          value={`${line.ordered_quantity} ${line.base_unit}`}
                        />
                        <InfoCard
                          label="Total Packed"
                          value={`${line.packed_quantity} ${line.base_unit}`}
                        />
                        <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
                          <p className="text-xs text-zinc-500">Available to Ship</p>
                          <p className="mt-2 font-semibold text-emerald-400">
                            {availablePacked} {line.base_unit}
                          </p>
                        </div>

                        <div>
                          <div className="flex items-center justify-between">
                            <label className="text-xs font-medium text-zinc-400">
                              Dispatch Qty
                            </label>
                            {maxDispatchable > 0 && currentQty !== maxDispatchable && (
                              <button
                                type="button"
                                onClick={() =>
                                  setQuantities({
                                    ...quantities,
                                    [line.id]: maxDispatchable,
                                  })
                                }
                                className="text-[11px] text-blue-400 hover:text-blue-300 underline"
                              >
                                Max ({maxDispatchable})
                              </button>
                            )}
                          </div>

                          <input
                            type="number"
                            min={0}
                            max={maxDispatchable}
                            disabled={maxDispatchable <= 0}
                            value={currentQty}
                            onChange={(e) => {
                              const val = Math.max(
                                0,
                                Math.min(
                                  maxDispatchable,
                                  Number(e.target.value) || 0
                                )
                              )
                              setQuantities({
                                ...quantities,
                                [line.id]: val,
                              })
                            }}
                            className="mt-2 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2 text-sm text-white focus:border-blue-500 focus:outline-none disabled:opacity-40"
                          />

                          <div className="mt-1.5 text-[11px] text-zinc-500">
                            {maxDispatchable <= 0 ? (
                              <span className="text-amber-400/80">0 units ready (needs packing)</span>
                            ) : (
                              <span>Cap: {maxDispatchable} {line.base_unit}</span>
                            )}
                          </div>
                        </div>
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>

            {/* TOTALS AND SUBMISSION */}
            <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-6">
              <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <span className="text-sm text-zinc-400">
                    Total Dispatch Allocation
                  </span>
                  <p className="text-2xl font-bold font-mono text-white">
                    {totalQuantity.toLocaleString()}{" "}
                    <span className="text-sm font-normal text-zinc-400">units</span>
                  </p>
                  <p className="mt-1 text-xs text-zinc-500">
                    Saved as <strong className="text-zinc-300">Prepared</strong>: packets are reserved for this shipment.
                    Use “Confirm Dispatch” on the next screen when the goods leave the factory.
                  </p>
                </div>

                <button
                  type="submit"
                  disabled={submitting || totalQuantity <= 0}
                  className="rounded-lg bg-green-600 px-8 py-3 text-sm font-semibold text-white shadow-md transition hover:bg-green-500 disabled:opacity-50"
                >
                  {submitting ? "Preparing Dispatch..." : "Prepare Dispatch"}
                </button>
              </div>
            </div>
          </>
        )}
      </form>
    </div>
  )
}

function InfoCard({
  label,
  value,
}: {
  label: string
  value: ReactNode
}) {
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
      <p className="text-xs text-zinc-500">{label}</p>
      <p className="mt-2 font-semibold text-zinc-200 truncate">{value}</p>
    </div>
  )
}
