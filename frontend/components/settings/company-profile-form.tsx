"use client"

import { useRouter } from "next/navigation"
import { FormEvent, useState } from "react"

import { authenticatedBrowserFetch } from "@/lib/api/browser-client"
import { extractErrorMessage } from "@/lib/api/invoicing-client"
import type { CompanyProfile } from "@/lib/api/company-server"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || ""

const inputClass =
  "w-full rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-zinc-500 focus:border-lime-400/60 focus:outline-none disabled:opacity-60"

const FIELDS: { key: keyof CompanyProfile; label: string; area?: boolean; hint?: string; numeric?: boolean }[] = [
  { key: "legal_name", label: "Legal name" },
  { key: "trade_name", label: "Trade name" },
  { key: "gstin", label: "GSTIN" },
  { key: "pan_number", label: "PAN" },
  { key: "state", label: "State", hint: "Decides CGST+SGST (same state) or IGST on sales." },
  { key: "state_code", label: "GST state code", hint: "First two digits of the GSTIN." },
  { key: "phone", label: "Phone" },
  { key: "email", label: "Email" },
  {
    key: "payment_reminder_days",
    label: "Payment reminder (days before due)",
    hint: "Invoices due within this many days show a reminder; overdue ones always do.",
    numeric: true,
  },
  {
    key: "financial_year_start_month",
    label: "Financial year starts (month 1-12)",
    hint: "4 = April. Used by the dashboard's financial year view.",
    numeric: true,
  },
  { key: "billing_address", label: "Billing address", area: true, hint: "Default on new purchase orders." },
  { key: "shipping_address", label: "Delivery address", area: true, hint: "Default on new purchase orders." },
]

export function CompanyProfileForm({ profile, canEdit }: { profile: CompanyProfile; canEdit: boolean }) {
  const router = useRouter()
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setMessage(null)
    const form = new FormData(event.currentTarget)
    const body: Record<string, string> = {}
    for (const field of FIELDS) body[field.key] = String(form.get(field.key) ?? "").trim()
    try {
      const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/company-profile/`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      })
      const data = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(extractErrorMessage(data) || "Could not save the company profile.")
      setMessage({ ok: true, text: "Company profile saved." })
      router.refresh()
    } catch (error) {
      setMessage({ ok: false, text: error instanceof Error ? error.message : "Could not save." })
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-4 rounded-2xl border border-white/10 bg-white/[0.03] p-6 sm:grid-cols-2">
      {FIELDS.map((field) => (
        <label key={field.key} className={`space-y-1 ${field.area ? "sm:col-span-2" : ""}`}>
          <span className="text-xs text-zinc-400">
            {field.label}
            {field.key === "state" && <span className="text-rose-400"> *</span>}
          </span>
          {field.area ? (
            <textarea
              name={field.key}
              rows={3}
              defaultValue={String(profile[field.key] ?? "")}
              disabled={!canEdit}
              className={inputClass}
            />
          ) : (
            <input
              name={field.key}
              defaultValue={String(profile[field.key] ?? "")}
              disabled={!canEdit}
              required={field.key === "state" || field.numeric}
              type={field.numeric ? "number" : "text"}
              min={field.numeric ? 0 : undefined}
              step={field.numeric ? 1 : undefined}
              className={inputClass}
            />
          )}
          {field.hint && <span className="block text-xs text-zinc-500">{field.hint}</span>}
        </label>
      ))}
      <div className="flex items-center justify-between gap-3 sm:col-span-2">
        <p className="text-xs text-zinc-500">
          {profile.updated_at
            ? `Last updated ${new Date(profile.updated_at).toLocaleString()}${profile.updated_by_email ? ` by ${profile.updated_by_email}` : ""}`
            : "Not yet completed by an admin."}
        </p>
        {canEdit && (
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-lime-500 px-4 py-2 text-sm font-semibold text-black transition hover:bg-lime-400 disabled:opacity-60"
          >
            {saving ? "Saving…" : "Save company profile"}
          </button>
        )}
      </div>
      {message && (
        <p className={`text-sm sm:col-span-2 ${message.ok ? "text-lime-300" : "text-rose-300"}`}>{message.text}</p>
      )}
    </form>
  )
}
