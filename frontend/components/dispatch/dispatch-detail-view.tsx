"use client"

import React, { useState } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"
import StatusBadge from "@/components/common/status-badge"
import DispatchItemRow from "./dispatch-item-row"
import {
  markDispatched,
  generateInvoiceForDispatch,
  confirmDelivery,
  extractErrorMessage,
  type DispatchInfo,
  type InvoiceInfo,
} from "@/lib/api/dispatch-client"

interface Props {
  dispatch: DispatchInfo
  initialInvoice: InvoiceInfo | null
}

export default function DispatchDetailView({ dispatch, initialInvoice }: Props) {
  const router = useRouter()
  const [dispatchData, setDispatchData] = useState<DispatchInfo>(dispatch)
  const [invoice, setInvoice] = useState<InvoiceInfo | null>(initialInvoice)

  // Loading states
  const [isDispatching, setIsDispatching] = useState(false)
  const [isGeneratingInvoice, setIsGeneratingInvoice] = useState(false)
  const [isConfirmingDelivery, setIsConfirmingDelivery] = useState(false)

  // Modals
  const [showDispatchModal, setShowDispatchModal] = useState(false)
  const [showInvoiceModal, setShowInvoiceModal] = useState(false)
  const [showDeliveryModal, setShowDeliveryModal] = useState(false)

  // Form states for modals
  const [invoiceRemarks, setInvoiceRemarks] = useState("")
  const [deliveredDate, setDeliveredDate] = useState(
    new Date().toISOString().substring(0, 10)
  )
  const [deliveryProofRef, setDeliveryProofRef] = useState("")
  const [deliveryNotes, setDeliveryNotes] = useState("")

  // Feedback notifications
  const [actionError, setActionError] = useState<string | null>(null)
  const [actionSuccess, setActionSuccess] = useState<string | null>(null)

  // 1. Confirm Dispatch (PREPARED -> DISPATCHED)
  async function handleConfirmDispatch() {
    setIsDispatching(true)
    setActionError(null)
    setActionSuccess(null)
    try {
      const updated = await markDispatched(dispatchData.id)
      setDispatchData(updated)
      setActionSuccess(`Shipment ${updated.dispatch_number} successfully dispatched!`)
      setShowDispatchModal(false)
      router.refresh()
    } catch (err) {
      setActionError(extractErrorMessage(err))
    } finally {
      setIsDispatching(false)
    }
  }

  // 2. Generate Sales Invoice
  async function handleGenerateInvoice() {
    setIsGeneratingInvoice(true)
    setActionError(null)
    setActionSuccess(null)
    try {
      const newInvoice = await generateInvoiceForDispatch(
        dispatchData.id,
        invoiceRemarks.trim() || undefined
      )
      setInvoice(newInvoice)
      setActionSuccess(`Sales Invoice ${newInvoice.invoice_number} generated successfully!`)
      setShowInvoiceModal(false)
      setInvoiceRemarks("")
      router.refresh()
    } catch (err) {
      setActionError(extractErrorMessage(err))
    } finally {
      setIsGeneratingInvoice(false)
    }
  }

  // 3. Confirm Customer Delivery (DISPATCHED -> DELIVERED)
  async function handleConfirmDelivery(e: React.FormEvent) {
    e.preventDefault()
    setIsConfirmingDelivery(true)
    setActionError(null)
    setActionSuccess(null)
    try {
      const updated = await confirmDelivery(dispatchData.id, {
        delivered_date: deliveredDate,
        delivery_proof_ref: deliveryProofRef.trim() || undefined,
        notes: deliveryNotes.trim() || undefined,
      })
      setDispatchData(updated)
      setActionSuccess(`Delivery confirmed for shipment ${updated.dispatch_number}!`)
      setShowDeliveryModal(false)
      router.refresh()
    } catch (err) {
      setActionError(extractErrorMessage(err))
    } finally {
      setIsConfirmingDelivery(false)
    }
  }

  const isPrepared = dispatchData.status === "PREPARED"
  const isDispatched = dispatchData.status === "DISPATCHED"
  const isDelivered = dispatchData.status === "DELIVERED"

  return (
    <div className="space-y-8 p-8 text-white">
      {/* ================================================= */}
      {/* NAVIGATION & BREADCRUMB */}
      {/* ================================================= */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-2 text-sm text-zinc-400">
          <Link href="/dispatch" className="transition hover:text-white">
            Dispatches
          </Link>
          <span>/</span>
          <span className="text-zinc-200 font-mono">{dispatchData.dispatch_number}</span>
        </div>

        <Link
          href="/dispatch"
          className="inline-flex items-center text-sm text-blue-400 hover:text-blue-300"
        >
          ← Back to Dispatches
        </Link>
      </div>

      {/* ================================================= */}
      {/* NOTIFICATION ALERTS */}
      {/* ================================================= */}
      {actionError && (
        <div className="flex items-center justify-between rounded-xl border border-red-800 bg-red-950/60 p-4 text-sm text-red-200">
          <div className="flex items-center gap-3">
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-red-800 text-xs font-bold">
              !
            </span>
            <p>{actionError}</p>
          </div>
          <button
            onClick={() => setActionError(null)}
            className="text-xs text-red-400 hover:text-white"
          >
            ✕ Dismiss
          </button>
        </div>
      )}

      {actionSuccess && (
        <div className="flex items-center justify-between rounded-xl border border-emerald-800 bg-emerald-950/60 p-4 text-sm text-emerald-200">
          <div className="flex items-center gap-3">
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-emerald-800 text-xs font-bold">
              ✓
            </span>
            <p>{actionSuccess}</p>
          </div>
          <button
            onClick={() => setActionSuccess(null)}
            className="text-xs text-emerald-400 hover:text-white"
          >
            ✕ Dismiss
          </button>
        </div>
      )}

      {/* ================================================= */}
      {/* HEADER CARD */}
      {/* ================================================= */}
      <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-6">
        <div className="flex flex-col gap-6 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-3">
              <h1 className="text-3xl font-bold font-mono tracking-tight text-white">
                {dispatchData.dispatch_number}
              </h1>
              <StatusBadge status={dispatchData.status} />
            </div>

            <p className="mt-2 text-zinc-400">
              Customer: <span className="font-semibold text-zinc-200">{dispatchData.customer_name}</span>
            </p>

            <div className="mt-3 flex flex-wrap items-center gap-4 text-sm text-zinc-400">
              <div>
                <span>Sales Order: </span>
                <Link
                  href={`/sales/${dispatchData.sales_order}`}
                  className="font-mono text-blue-400 hover:text-blue-300 underline underline-offset-2"
                >
                  {dispatchData.sales_order_number}
                </Link>
              </div>
              <span>•</span>
              <div>
                <span>Dispatch Date: </span>
                <span className="text-zinc-200 font-medium">{dispatchData.dispatch_date}</span>
              </div>
            </div>
          </div>

          {/* ================================================= */}
          {/* LIFECYCLE ACTION BUTTONS */}
          {/* ================================================= */}
          <div className="flex flex-wrap items-center gap-3">
            {/* Step 1: PREPARED -> Confirm Dispatch */}
            {isPrepared && (
              <button
                type="button"
                onClick={() => setShowDispatchModal(true)}
                className="rounded-lg bg-blue-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/50"
              >
                Confirm Dispatch (Ship Goods)
              </button>
            )}

            {/* Step 2: DISPATCHED or DELIVERED -> Generate Sales Invoice */}
            {(isDispatched || isDelivered) && !invoice && (
              <button
                type="button"
                onClick={() => setShowInvoiceModal(true)}
                className="rounded-lg bg-purple-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-purple-500 focus:outline-none focus:ring-2 focus:ring-purple-500/50"
              >
                Generate Sales Invoice
              </button>
            )}

            {/* Step 3: DISPATCHED -> Confirm Customer Delivery */}
            {isDispatched && (
              <button
                type="button"
                onClick={() => setShowDeliveryModal(true)}
                className="rounded-lg bg-emerald-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-500 focus:outline-none focus:ring-2 focus:ring-emerald-500/50"
              >
                Confirm Customer Delivery
              </button>
            )}

            {/* Status indicators */}
            {isDelivered && (
              <span className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-800 bg-emerald-950/40 px-3 py-2 text-xs font-medium text-emerald-400">
                <span className="h-2 w-2 rounded-full bg-emerald-400" />
                Delivery Handover Completed
              </span>
            )}
          </div>
        </div>

        {/* FULFILMENT STRATEGY NOTICE */}
        <div className="mt-6 rounded-lg border border-zinc-800/80 bg-zinc-950/60 p-3.5 text-xs text-zinc-400">
          <p className="font-medium text-zinc-300">Fulfilment Strategy Decoupled from Shortage Recovery</p>
          <p className="mt-1 leading-relaxed text-zinc-500">
            Dispatch operates independently of production shortage resolution. Ready packed quantities can be dispatched
            immediately (<strong>Strategy A – Partial Dispatch</strong>) leaving the remaining balance open, or held until all items
            are packed (<strong>Strategy B – Hold &amp; Complete</strong>).
          </p>
        </div>
      </div>

      {/* ================================================= */}
      {/* METRICS & LOGISTICS CARDS */}
      {/* ================================================= */}
      <div className="grid gap-4 sm:grid-cols-2 md:grid-cols-4">
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <p className="text-xs text-zinc-500">Total Quantity</p>
          <p className="mt-2 text-2xl font-bold text-white">
            {Number(dispatchData.total_quantity).toLocaleString()}{" "}
            <span className="text-sm font-normal text-zinc-400">units</span>
          </p>
        </div>

        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <p className="text-xs text-zinc-500">Delivery Partner</p>
          <p className="mt-2 text-lg font-semibold text-white">
            {dispatchData.delivery_partner || "Direct / Self"}
          </p>
        </div>

        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <p className="text-xs text-zinc-500">Vehicle Number</p>
          <p className="mt-2 text-lg font-mono font-semibold text-white">
            {dispatchData.vehicle_number || "-"}
          </p>
        </div>

        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4">
          <p className="text-xs text-zinc-500">AWB / Consignment Ref</p>
          <p className="mt-2 text-lg font-mono font-semibold text-white">
            {dispatchData.awb_number || "-"}
          </p>
        </div>
      </div>

      {/* ================================================= */}
      {/* DELIVERY AUDIT CARD (WHEN DELIVERED) */}
      {/* ================================================= */}
      {isDelivered && (
        <div className="rounded-xl border border-emerald-900/40 bg-zinc-900 p-6">
          <div className="flex items-center gap-2">
            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-emerald-900 text-xs text-emerald-300 font-bold">
              ✓
            </span>
            <h3 className="text-lg font-semibold text-white">
              Customer Delivery Confirmation Record
            </h3>
          </div>

          <div className="mt-4 grid gap-4 sm:grid-cols-3">
            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
              <p className="text-xs text-zinc-500">Delivered Date</p>
              <p className="mt-1 font-semibold text-zinc-200">
                {dispatchData.delivered_date || "Recorded"}
              </p>
            </div>

            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
              <p className="text-xs text-zinc-500">Delivery Proof / POD Ref</p>
              <p className="mt-1 font-mono font-semibold text-zinc-200">
                {dispatchData.delivery_proof_ref || "None specified"}
              </p>
            </div>

            <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
              <p className="text-xs text-zinc-500">Delivery Notes</p>
              <p className="mt-1 text-sm text-zinc-300">
                {dispatchData.delivery_notes || "No notes"}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* ================================================= */}
      {/* SALES INVOICE CARD (IF ISSUED) */}
      {/* ================================================= */}
      {invoice && (
        <div className="rounded-xl border border-purple-900/40 bg-zinc-900 p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <div className="flex items-center gap-3">
                <h3 className="text-xl font-bold font-mono text-white">
                  {invoice.invoice_number}
                </h3>
                <StatusBadge status={invoice.status} />
              </div>
              <p className="mt-1 text-xs text-zinc-400">
                Invoice Date: {invoice.invoice_date}
                {invoice.remarks && ` • ${invoice.remarks}`}
              </p>
            </div>

            <div className="sm:text-right">
              <p className="text-2xl font-bold font-mono text-purple-300">
                ₹{parseFloat(invoice.total_amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}
              </p>
              <p className="text-xs text-zinc-500">Total Invoice Amount</p>
            </div>
          </div>

          {invoice.items && invoice.items.length > 0 && (
            <div className="mt-6 overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-zinc-800 text-xs uppercase text-zinc-400">
                    <th className="py-2.5">Item</th>
                    <th className="py-2.5 text-right">Quantity</th>
                    <th className="py-2.5 text-right">Rate</th>
                    <th className="py-2.5 text-right">Amount</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/60">
                  {invoice.items.map((invItem) => (
                    <tr key={invItem.id} className="text-zinc-300">
                      <td className="py-3 font-medium">
                        {invItem.product_name || `Product #${invItem.product}`}
                      </td>
                      <td className="py-3 text-right">
                        {Number(invItem.quantity).toLocaleString()}
                      </td>
                      <td className="py-3 text-right font-mono">
                        ₹{parseFloat(invItem.rate).toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                      </td>
                      <td className="py-3 text-right font-mono font-semibold text-white">
                        ₹{parseFloat(invItem.amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* ================================================= */}
      {/* DISPATCH ITEMS BREAKDOWN */}
      {/* ================================================= */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-xl font-bold text-white">
            Dispatch Items ({dispatchData.items.length})
          </h2>
          <span className="text-xs text-zinc-400">
            Total {Number(dispatchData.total_quantity).toLocaleString()} units allocated
          </span>
        </div>

        <div className="space-y-3">
          {dispatchData.items.map((item) => (
            <DispatchItemRow key={item.id} item={item} />
          ))}
        </div>
      </div>

      {/* ================================================= */}
      {/* MODAL 1: CONFIRM DISPATCH */}
      {/* ================================================= */}
      {showDispatchModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl">
            <h3 className="text-xl font-bold text-white">Confirm Shipment Dispatch</h3>
            <p className="mt-2 text-sm text-zinc-400">
              Are you sure you want to confirm dispatch for shipment{" "}
              <strong className="text-white font-mono">{dispatchData.dispatch_number}</strong>?
            </p>

            <div className="my-5 rounded-xl border border-zinc-800 bg-zinc-950 p-4 text-xs space-y-2">
              <div className="flex justify-between">
                <span className="text-zinc-500">Destination Order:</span>
                <span className="font-mono text-zinc-300">{dispatchData.sales_order_number}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-zinc-500">Customer:</span>
                <span className="text-zinc-300">{dispatchData.customer_name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-zinc-500">Total Quantity:</span>
                <span className="font-semibold text-zinc-200">
                  {Number(dispatchData.total_quantity).toLocaleString()} units
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-zinc-500">Carrier:</span>
                <span className="text-zinc-300">{dispatchData.delivery_partner || "Direct"}</span>
              </div>
            </div>

            <p className="text-xs text-amber-400/90 leading-relaxed">
              ⚠ This action moves the shipment status to <strong>DISPATCHED</strong> and updates the customer order fulfilled quantities.
            </p>

            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                disabled={isDispatching}
                onClick={() => setShowDispatchModal(false)}
                className="rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={isDispatching}
                onClick={handleConfirmDispatch}
                className="rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
              >
                {isDispatching ? "Confirming..." : "Confirm & Ship"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ================================================= */}
      {/* MODAL 2: GENERATE SALES INVOICE */}
      {/* ================================================= */}
      {showInvoiceModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl">
            <h3 className="text-xl font-bold text-white">Generate Sales Invoice</h3>
            <p className="mt-2 text-sm text-zinc-400">
              Generate a formal sales tax invoice for shipment{" "}
              <strong className="text-white font-mono">{dispatchData.dispatch_number}</strong>.
            </p>

            <div className="my-5 space-y-4">
              <div>
                <label className="text-xs font-medium text-zinc-400">
                  Remarks / Terms (Optional)
                </label>
                <input
                  type="text"
                  placeholder="e.g. Net 30 days, PO ref #1234"
                  value={invoiceRemarks}
                  onChange={(e) => setInvoiceRemarks(e.target.value)}
                  className="mt-1.5 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-sm text-white placeholder-zinc-500 focus:border-purple-500 focus:outline-none"
                />
              </div>

              <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3 text-xs text-zinc-400 space-y-1">
                <p>• Total quantity to invoice: <strong>{dispatchData.total_quantity} units</strong></p>
                <p>• Prices will be applied directly from approved Sales Order line rates.</p>
              </div>
            </div>

            <div className="mt-6 flex justify-end gap-3">
              <button
                type="button"
                disabled={isGeneratingInvoice}
                onClick={() => setShowInvoiceModal(false)}
                className="rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={isGeneratingInvoice}
                onClick={handleGenerateInvoice}
                className="rounded-lg bg-purple-600 px-5 py-2 text-sm font-semibold text-white hover:bg-purple-500 disabled:opacity-50"
              >
                {isGeneratingInvoice ? "Generating..." : "Generate Invoice"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ================================================= */}
      {/* MODAL 3: CONFIRM CUSTOMER DELIVERY */}
      {/* ================================================= */}
      {showDeliveryModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl">
            <h3 className="text-xl font-bold text-white">Confirm Customer Delivery</h3>
            <p className="mt-2 text-sm text-zinc-400">
              Record receipt and handover confirmation for shipment{" "}
              <strong className="text-white font-mono">{dispatchData.dispatch_number}</strong>.
            </p>

            <form onSubmit={handleConfirmDelivery} className="my-5 space-y-4">
              <div>
                <label className="text-xs font-medium text-zinc-400">
                  Delivered Date <span className="text-red-400">*</span>
                </label>
                <input
                  type="date"
                  required
                  value={deliveredDate}
                  onChange={(e) => setDeliveredDate(e.target.value)}
                  className="mt-1.5 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="text-xs font-medium text-zinc-400">
                  Delivery Proof Reference / POD #
                </label>
                <input
                  type="text"
                  placeholder="e.g. POD-88912, Signed LR copy"
                  value={deliveryProofRef}
                  onChange={(e) => setDeliveryProofRef(e.target.value)}
                  className="mt-1.5 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-sm text-white placeholder-zinc-500 focus:border-emerald-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="text-xs font-medium text-zinc-400">
                  Delivery Notes
                </label>
                <textarea
                  rows={2}
                  placeholder="Consignee signature, receiving dock, inspection notes..."
                  value={deliveryNotes}
                  onChange={(e) => setDeliveryNotes(e.target.value)}
                  className="mt-1.5 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-sm text-white placeholder-zinc-500 focus:border-emerald-500 focus:outline-none"
                />
              </div>

              <div className="mt-6 flex justify-end gap-3">
                <button
                  type="button"
                  disabled={isConfirmingDelivery}
                  onClick={() => setShowDeliveryModal(false)}
                  className="rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isConfirmingDelivery}
                  className="rounded-lg bg-emerald-600 px-5 py-2 text-sm font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                >
                  {isConfirmingDelivery ? "Saving..." : "Confirm Delivery"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
