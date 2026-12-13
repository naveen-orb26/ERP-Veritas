"use client"

import { useRouter } from "next/navigation"
import { useState } from "react"

import {
  markInvoicePayment,
  markInvoicePostedToTally,
  type SalesInvoice,
} from "@/lib/api/invoicing-client"

const inputClass =
  "rounded-md border border-white/10 bg-white/5 px-2 py-1 text-xs text-white focus:border-lime-400/60 focus:outline-none"

function localToday() {
  const now = new Date()
  const offset = now.getTimezoneOffset() * 60000
  return new Date(now.getTime() - offset).toISOString().slice(0, 10)
}

/** Register actions: enter in Tally (drafts), mark paid / unpaid (Tally invoices). */
export function InvoiceRowActions({ invoice }: { invoice: SalesInvoice }) {
  const router = useRouter()
  const [mode, setMode] = useState<"" | "tally" | "paid">("")
  const [number, setNumber] = useState("")
  const [day, setDay] = useState(localToday())
  const [remarks, setRemarks] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError("")
    try {
      await action()
      setMode("")
      router.refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.")
    } finally {
      setBusy(false)
    }
  }

  const hasLegacyPayments = invoice.status === "PARTIAL"

  // Each form starts fresh: today's date, no leftover input or error.
  function open(next: "tally" | "paid") {
    setDay(localToday())
    setNumber("")
    setRemarks("")
    setError("")
    setMode(next)
  }

  if (mode === "tally") {
    return (
      <div className="flex flex-wrap items-center gap-1">
        <input className={`${inputClass} w-28`} placeholder="Tally no." value={number} onChange={(e) => setNumber(e.target.value)} />
        <input className={inputClass} type="date" max={localToday()} value={day} onChange={(e) => setDay(e.target.value)} />
        <button
          type="button"
          disabled={busy || !number.trim()}
          onClick={() => run(() => markInvoicePostedToTally(invoice.id, { tally_invoice_number: number.trim(), tally_invoice_date: day }))}
          className="rounded-md bg-lime-500 px-2 py-1 text-xs font-semibold text-black disabled:opacity-50"
        >
          Save
        </button>
        <button type="button" onClick={() => setMode("")} className="px-1 text-xs text-zinc-400">
          Cancel
        </button>
        {error && <p className="w-full text-xs text-rose-300">{error}</p>}
      </div>
    )
  }

  if (mode === "paid") {
    return (
      <div className="flex flex-wrap items-center gap-1">
        <input
          className={inputClass}
          type="date"
          min={invoice.tally_invoice_date ?? undefined}
          max={localToday()}
          value={day}
          onChange={(e) => setDay(e.target.value)}
          aria-label="Paid on"
        />
        <input className={`${inputClass} w-32`} placeholder="Remarks (optional)" value={remarks} onChange={(e) => setRemarks(e.target.value)} />
        <button
          type="button"
          disabled={busy || !day}
          onClick={() => run(() => markInvoicePayment(invoice.id, { paid: true, paid_on: day, remarks }))}
          className="rounded-md bg-lime-500 px-2 py-1 text-xs font-semibold text-black disabled:opacity-50"
        >
          Mark paid
        </button>
        <button type="button" onClick={() => setMode("")} className="px-1 text-xs text-zinc-400">
          Cancel
        </button>
        {error && <p className="w-full text-xs text-rose-300">{error}</p>}
      </div>
    )
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      {invoice.draft_status === "DRAFT" && (
        <button type="button" onClick={() => open("tally")} className="rounded-md border border-white/10 px-2 py-1 text-xs text-zinc-200 hover:bg-white/5">
          Mark entered in Tally
        </button>
      )}
      {invoice.draft_status === "POSTED_TO_TALLY" && invoice.status !== "PAID" && !hasLegacyPayments && (
        <button type="button" onClick={() => open("paid")} className="rounded-md border border-white/10 px-2 py-1 text-xs text-zinc-200 hover:bg-white/5">
          Mark paid
        </button>
      )}
      {invoice.status === "PAID" && !hasLegacyPayments && (
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            if (window.confirm(`Mark ${invoice.tally_invoice_number || invoice.invoice_number} as unpaid again? Reminders will reopen.`)) {
              run(() => markInvoicePayment(invoice.id, { paid: false }))
            }
          }}
          className="rounded-md px-2 py-1 text-xs text-zinc-400 hover:text-zinc-200"
        >
          Mark unpaid
        </button>
      )}
      {error && <p className="w-full text-xs text-rose-300">{error}</p>}
    </div>
  )
}
