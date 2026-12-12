"use client"

import React, { useState } from "react"
import StatusBadge from "@/components/common/status-badge"
import type { DispatchInfo } from "@/lib/api/dispatch-client"
import {
  adjustInvoiceQuantities,
  deleteInvoiceDraft,
  extractErrorMessage,
  formatCurrency,
  markInvoicePostedToTally,
  type SalesInvoice,
  type SalesInvoiceItem,
} from "@/lib/api/invoicing-client"

interface Props {
  dispatch: DispatchInfo
  invoices: SalesInvoice[]
  /** Called after any successful change so the parent can reload dispatch + drafts. */
  onChanged: (message: string) => Promise<void> | void
}

type Mode =
  | { kind: "adjust"; invoice: SalesInvoice }
  | { kind: "post"; invoice: SalesInvoice }
  | { kind: "delete"; invoice: SalesInvoice }
  | null

function today(): string {
  const now = new Date()
  const offset = now.getTimezoneOffset() * 60000
  return new Date(now.getTime() - offset).toISOString().substring(0, 10)
}

function quantityOnDraft(invoice: SalesInvoice, dispatchItemId: number): number {
  return invoice.items
    .filter((item) => item.dispatch_item === dispatchItemId)
    .reduce((sum, item) => sum + item.quantity, 0)
}

function taxLabel(item: SalesInvoiceItem): string {
  const igst = parseFloat(item.igst_amount)
  if (igst > 0) return `IGST ${item.gst_percentage}%`
  const cgst = parseFloat(item.cgst_amount)
  if (cgst > 0) return `CGST+SGST ${item.gst_percentage}%`
  return `GST ${item.gst_percentage}%`
}

export default function InvoiceDraftsCard({ dispatch, invoices, onChanged }: Props) {
  const [mode, setMode] = useState<Mode>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // Adjust form: dispatch item id -> quantity string
  const [quantities, setQuantities] = useState<Record<number, string>>({})
  // Post form
  const [tallyNumber, setTallyNumber] = useState("")
  const [tallyDate, setTallyDate] = useState(today())

  function open(next: Mode) {
    setError(null)
    if (next?.kind === "adjust") {
      const initial: Record<number, string> = {}
      for (const item of dispatch.items) {
        initial[item.id] = String(quantityOnDraft(next.invoice, item.id))
      }
      setQuantities(initial)
    }
    if (next?.kind === "post") {
      setTallyNumber(next.invoice.tally_invoice_number || "")
      setTallyDate(next.invoice.tally_invoice_date || today())
    }
    setMode(next)
  }

  function close() {
    if (busy) return
    setMode(null)
    setError(null)
  }

  /** Max this draft may bill for a dispatch item: what it bills now + what nobody bills yet. */
  function maxFor(invoice: SalesInvoice, dispatchItemId: number): number {
    const item = dispatch.items.find((i) => i.id === dispatchItemId)
    return quantityOnDraft(invoice, dispatchItemId) + (item?.uninvoiced_quantity ?? 0)
  }

  async function submitAdjust(e: React.FormEvent) {
    e.preventDefault()
    if (mode?.kind !== "adjust") return
    const invoice = mode.invoice

    const items: { dispatch_item: number; quantity: number }[] = []
    for (const dispatchItem of dispatch.items) {
      const raw = (quantities[dispatchItem.id] ?? "").trim()
      const qty = raw === "" ? 0 : Number(raw)
      const max = maxFor(invoice, dispatchItem.id)
      if (!Number.isInteger(qty) || qty < 0) {
        setError(`${dispatchItem.sr_number}: quantity must be a whole number of 0 or more.`)
        return
      }
      if (qty > max) {
        setError(`${dispatchItem.sr_number}: at most ${max} units can be billed on this draft.`)
        return
      }
      items.push({ dispatch_item: dispatchItem.id, quantity: qty })
    }
    if (items.every((i) => i.quantity === 0)) {
      setError("A draft must bill at least one unit. Delete the draft instead.")
      return
    }

    setBusy(true)
    setError(null)
    try {
      const updated = await adjustInvoiceQuantities(invoice.id, { items })
      setMode(null)
      await onChanged(`Quantities updated on ${updated.invoice_number}.`)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  async function submitPost(e: React.FormEvent) {
    e.preventDefault()
    if (mode?.kind !== "post") return
    const number = tallyNumber.trim()
    if (!number) {
      setError("Enter the invoice number issued by Tally.")
      return
    }
    if (!tallyDate) {
      setError("Enter the Tally invoice date.")
      return
    }
    if (tallyDate > today()) {
      setError("Tally invoice date cannot be in the future.")
      return
    }

    setBusy(true)
    setError(null)
    try {
      const updated = await markInvoicePostedToTally(mode.invoice.id, {
        tally_invoice_number: number,
        tally_invoice_date: tallyDate,
      })
      setMode(null)
      await onChanged(
        `${updated.invoice_number} recorded as Tally invoice ${updated.tally_invoice_number}.`
      )
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  async function submitDelete() {
    if (mode?.kind !== "delete") return
    setBusy(true)
    setError(null)
    try {
      const number = mode.invoice.invoice_number
      await deleteInvoiceDraft(mode.invoice.id)
      setMode(null)
      await onChanged(`Draft ${number} deleted. Its quantities can be drafted again.`)
    } catch (err) {
      setError(extractErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  if (invoices.length === 0) return null

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
        <h2 className="text-xl font-bold text-white">Invoice Drafts for Tally ({invoices.length})</h2>
        <p className="text-xs text-zinc-400">
          Key each draft into Tally, then record the Tally invoice number here.
        </p>
      </div>

      {invoices.map((invoice) => {
        const isDraft = invoice.draft_status === "DRAFT"
        return (
          <div key={invoice.id} className="rounded-xl border border-purple-900/40 bg-zinc-900 p-6">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
              <div>
                <div className="flex flex-wrap items-center gap-3">
                  <h3 className="text-lg font-bold font-mono text-white">{invoice.invoice_number}</h3>
                  <StatusBadge status={invoice.draft_status} />
                </div>
                <p className="mt-1 text-xs text-zinc-400">
                  Drafted {invoice.invoice_date}
                  {invoice.created_by_email && ` by ${invoice.created_by_email}`}
                  {invoice.remarks && ` • ${invoice.remarks}`}
                </p>
                {!isDraft && (
                  <p className="mt-2 text-sm text-emerald-300">
                    Tally invoice <span className="font-mono font-semibold">{invoice.tally_invoice_number}</span>
                    {" "}dated {invoice.tally_invoice_date}
                    {invoice.posted_to_tally_by_email && (
                      <span className="text-zinc-400"> • recorded by {invoice.posted_to_tally_by_email}</span>
                    )}
                  </p>
                )}
              </div>

              <div className="grid grid-cols-3 gap-4 text-right">
                <div>
                  <p className="text-xs text-zinc-500">Taxable</p>
                  <p className="font-mono text-sm text-zinc-200">{formatCurrency(invoice.taxable_amount)}</p>
                </div>
                <div>
                  <p className="text-xs text-zinc-500">GST</p>
                  <p className="font-mono text-sm text-zinc-200">{formatCurrency(invoice.tax_amount)}</p>
                </div>
                <div>
                  <p className="text-xs text-zinc-500">Total</p>
                  <p className="font-mono text-lg font-bold text-purple-300">{formatCurrency(invoice.total_amount)}</p>
                </div>
              </div>
            </div>

            <div className="mt-5 overflow-x-auto">
              <table className="w-full min-w-[720px] text-left text-sm">
                <thead>
                  <tr className="border-b border-zinc-800 text-xs uppercase text-zinc-400">
                    <th className="py-2.5">Item</th>
                    <th className="py-2.5">HSN</th>
                    <th className="py-2.5 text-right">Qty</th>
                    <th className="py-2.5 text-right">Rate</th>
                    <th className="py-2.5 text-right">Taxable</th>
                    <th className="py-2.5 text-right">Tax</th>
                    <th className="py-2.5 text-right">Total</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/60">
                  {invoice.items.map((item) => (
                    <tr key={item.id} className="text-zinc-300">
                      <td className="py-3">
                        <p className="font-medium text-zinc-200">{item.product_name}</p>
                        <p className="font-mono text-xs text-zinc-500">
                          {item.sr_number}
                          {item.is_approved_excess && (
                            <span className="ml-2 rounded border border-amber-700 bg-amber-950/40 px-1.5 py-0.5 font-sans text-[10px] uppercase text-amber-300">
                              Approved excess
                            </span>
                          )}
                        </p>
                      </td>
                      <td className="py-3 font-mono text-xs">{item.hsn_code || "-"}</td>
                      <td className="py-3 text-right">{item.quantity.toLocaleString()}</td>
                      <td className="py-3 text-right font-mono">{formatCurrency(item.rate)}</td>
                      <td className="py-3 text-right font-mono">{formatCurrency(item.amount)}</td>
                      <td className="py-3 text-right font-mono">
                        {formatCurrency(item.tax_amount)}
                        <p className="text-[10px] text-zinc-500">{taxLabel(item)}</p>
                      </td>
                      <td className="py-3 text-right font-mono font-semibold text-white">
                        {formatCurrency(item.total_amount)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="mt-5 flex flex-wrap justify-end gap-3">
              {isDraft ? (
                <>
                  <button
                    type="button"
                    onClick={() => open({ kind: "delete", invoice })}
                    className="rounded-lg border border-red-900 px-4 py-2 text-sm text-red-300 hover:bg-red-950/50"
                  >
                    Delete Draft
                  </button>
                  <button
                    type="button"
                    onClick={() => open({ kind: "adjust", invoice })}
                    className="rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-200 hover:bg-zinc-800"
                  >
                    Adjust Quantities
                  </button>
                  <button
                    type="button"
                    onClick={() => open({ kind: "post", invoice })}
                    className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-500"
                  >
                    Mark Entered in Tally
                  </button>
                </>
              ) : (
                <button
                  type="button"
                  onClick={() => open({ kind: "post", invoice })}
                  className="rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-300 hover:bg-zinc-800"
                >
                  Correct Tally Reference
                </button>
              )}
            </div>
          </div>
        )
      })}

      {/* ================================================= */}
      {/* MODALS */}
      {/* ================================================= */}
      {mode && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl">
            {mode.kind === "adjust" && (
              <form onSubmit={submitAdjust}>
                <h3 className="text-xl font-bold text-white">Adjust Quantities</h3>
                <p className="mt-2 text-sm text-zinc-400">
                  <span className="font-mono text-white">{mode.invoice.invoice_number}</span>. Rates and GST stay as
                  per the Sales Order. Units you remove can be billed on another draft.
                </p>

                <div className="my-5 space-y-3">
                  {dispatch.items.map((dispatchItem) => {
                    const max = maxFor(mode.invoice, dispatchItem.id)
                    return (
                      <div
                        key={dispatchItem.id}
                        className="flex items-center justify-between gap-4 rounded-lg border border-zinc-800 bg-zinc-950 p-3"
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-zinc-200">{dispatchItem.product_name}</p>
                          <p className="font-mono text-xs text-zinc-500">
                            {dispatchItem.sr_number} • dispatched {dispatchItem.dispatched_quantity} • max here {max}
                          </p>
                        </div>
                        <input
                          type="number"
                          min={0}
                          max={max}
                          step={1}
                          disabled={max === 0}
                          value={quantities[dispatchItem.id] ?? ""}
                          onChange={(e) =>
                            setQuantities((prev) => ({ ...prev, [dispatchItem.id]: e.target.value }))
                          }
                          className="w-28 rounded-lg border border-zinc-700 bg-zinc-900 p-2 text-right text-sm text-white focus:border-purple-500 focus:outline-none disabled:opacity-40"
                        />
                      </div>
                    )
                  })}
                </div>

                {error && <p className="mb-3 text-sm text-red-300">{error}</p>}

                <div className="flex justify-end gap-3">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={close}
                    className="rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={busy}
                    className="rounded-lg bg-purple-600 px-5 py-2 text-sm font-semibold text-white hover:bg-purple-500 disabled:opacity-50"
                  >
                    {busy ? "Saving..." : "Save Quantities"}
                  </button>
                </div>
              </form>
            )}

            {mode.kind === "post" && (
              <form onSubmit={submitPost}>
                <h3 className="text-xl font-bold text-white">
                  {mode.invoice.draft_status === "DRAFT" ? "Mark Entered in Tally" : "Correct Tally Reference"}
                </h3>
                <p className="mt-2 text-sm text-zinc-400">
                  Draft <span className="font-mono text-white">{mode.invoice.invoice_number}</span> •{" "}
                  {formatCurrency(mode.invoice.total_amount)}.{" "}
                  {mode.invoice.draft_status === "DRAFT" &&
                    "Once recorded, the draft is locked and can no longer be edited or deleted."}
                </p>

                <div className="my-5 space-y-4">
                  <div>
                    <label className="text-xs font-medium text-zinc-400">
                      Tally Invoice Number <span className="text-red-400">*</span>
                    </label>
                    <input
                      type="text"
                      maxLength={50}
                      required
                      value={tallyNumber}
                      onChange={(e) => setTallyNumber(e.target.value)}
                      placeholder="As shown in Tally"
                      className="mt-1.5 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-sm text-white placeholder-zinc-500 focus:border-emerald-500 focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="text-xs font-medium text-zinc-400">
                      Tally Invoice Date <span className="text-red-400">*</span>
                    </label>
                    <input
                      type="date"
                      required
                      max={today()}
                      value={tallyDate}
                      onChange={(e) => setTallyDate(e.target.value)}
                      className="mt-1.5 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
                    />
                  </div>
                </div>

                {error && <p className="mb-3 text-sm text-red-300">{error}</p>}

                <div className="flex justify-end gap-3">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={close}
                    className="rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={busy}
                    className="rounded-lg bg-emerald-600 px-5 py-2 text-sm font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                  >
                    {busy ? "Saving..." : "Save Tally Reference"}
                  </button>
                </div>
              </form>
            )}

            {mode.kind === "delete" && (
              <div>
                <h3 className="text-xl font-bold text-white">Delete Draft?</h3>
                <p className="mt-2 text-sm text-zinc-400">
                  Delete <span className="font-mono text-white">{mode.invoice.invoice_number}</span> (
                  {formatCurrency(mode.invoice.total_amount)})? Its quantities return to unbilled and a new draft can
                  be generated. The deletion is recorded in the activity log.
                </p>

                {error && <p className="mt-3 text-sm text-red-300">{error}</p>}

                <div className="mt-6 flex justify-end gap-3">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={close}
                    className="rounded-lg border border-zinc-700 px-4 py-2 text-sm text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
                  >
                    Cancel
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={submitDelete}
                    className="rounded-lg bg-red-600 px-5 py-2 text-sm font-semibold text-white hover:bg-red-500 disabled:opacity-50"
                  >
                    {busy ? "Deleting..." : "Delete Draft"}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}
