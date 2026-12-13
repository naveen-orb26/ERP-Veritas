"use client"

import { useRouter } from "next/navigation"
import { FormEvent, useState } from "react"

import { authenticatedBrowserFetch } from "@/lib/api/browser-client"
import { extractErrorMessage } from "@/lib/api/invoicing-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || ""

type Option = { id: number; label: string }

const inputClass =
  "w-full rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm dark:border-zinc-700 dark:bg-zinc-950"

/**
 * Opening stock and counted corrections (manager+). Every adjustment needs a
 * reason and lands in the stock ledger and the activity log.
 */
export function StockAdjustForm({ warehouses, sources }: { warehouses: Option[]; sources: Option[] }) {
  const router = useRouter()
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const formElement = event.currentTarget
    const form = new FormData(formElement)
    const body = Object.fromEntries(form.entries())
    setBusy(true)
    setMessage(null)
    try {
      const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/stock-ledger/adjust/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(extractErrorMessage(data) || "Adjustment failed.")
      setMessage({ ok: true, text: "Stock updated." })
      formElement.reset()
      router.refresh()
    } catch (error) {
      setMessage({ ok: false, text: error instanceof Error ? error.message : "Adjustment failed." })
    } finally {
      setBusy(false)
    }
  }

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="rounded-xl border border-zinc-300 px-4 py-2 text-sm font-medium dark:border-zinc-700"
      >
        Adjust stock
      </button>
    )
  }

  return (
    <form
      onSubmit={onSubmit}
      className="grid gap-3 rounded-2xl border border-zinc-200 p-4 dark:border-zinc-800 md:grid-cols-6"
    >
      <label className="space-y-1 md:col-span-2">
        <span className="text-xs text-zinc-500">Material source</span>
        <select name="material_source" required className={inputClass}>
          {sources.map((source) => (
            <option key={source.id} value={source.id}>{source.label}</option>
          ))}
        </select>
      </label>
      <label className="space-y-1">
        <span className="text-xs text-zinc-500">Store</span>
        <select name="warehouse" required className={inputClass}>
          {warehouses.map((warehouse) => (
            <option key={warehouse.id} value={warehouse.id}>{warehouse.label}</option>
          ))}
        </select>
      </label>
      <label className="space-y-1">
        <span className="text-xs text-zinc-500">Type</span>
        <select name="movement_type" required className={inputClass}>
          <option value="OPENING">Opening stock</option>
          <option value="ADJUSTMENT_IN">Adjustment in (+)</option>
          <option value="ADJUSTMENT_OUT">Adjustment out (−)</option>
        </select>
      </label>
      <label className="space-y-1">
        <span className="text-xs text-zinc-500">Quantity (stock unit)</span>
        <input name="quantity" type="number" min="0.0001" step="0.0001" required className={inputClass} />
      </label>
      <label className="space-y-1 md:col-span-6">
        <span className="text-xs text-zinc-500">Reason</span>
        <input name="remarks" required placeholder="e.g. Opening count on 13 Dec; damaged bag written off" className={inputClass} />
      </label>
      <div className="flex items-center justify-end gap-2 md:col-span-6">
        {message && <span className={`mr-auto text-sm ${message.ok ? "text-green-600" : "text-rose-500"}`}>{message.text}</span>}
        <button type="button" onClick={() => setOpen(false)} className="rounded-lg px-4 py-2 text-sm">
          Close
        </button>
        <button
          type="submit"
          disabled={busy}
          className="rounded-lg bg-zinc-900 px-4 py-2 text-sm font-medium text-white disabled:opacity-60 dark:bg-white dark:text-black"
        >
          {busy ? "Saving…" : "Save adjustment"}
        </button>
      </div>
    </form>
  )
}
