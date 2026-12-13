"use client"

import { useRouter } from "next/navigation"
import { FormEvent, useState } from "react"

import { proposeCompanyChange } from "@/lib/api/company-client"
import type { CompanyProfile } from "@/lib/api/company-server"

const inputClass =
  "w-full rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-zinc-500 focus:border-lime-400/60 focus:outline-none disabled:opacity-60"

type Field = { key: keyof CompanyProfile; label: string; area?: boolean; hint?: string; numeric?: boolean; required?: boolean }

export const COMPANY_FIELDS: Field[] = [
  { key: "legal_name", label: "Legal name", required: true },
  { key: "trade_name", label: "Trade name" },
  { key: "gstin", label: "GSTIN", required: true },
  { key: "pan_number", label: "PAN", required: true },
  { key: "state", label: "State", required: true, hint: "Decides CGST+SGST (same state) or IGST on sales." },
  { key: "state_code", label: "GST state code", required: true, hint: "First two digits of the GSTIN." },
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
  { key: "billing_address", label: "Billing address", area: true, required: true, hint: "Default on new purchase orders." },
  { key: "shipping_address", label: "Delivery address", area: true, required: true, hint: "Default on new purchase orders." },
]

export const COMPANY_FIELD_LABELS: Record<string, string> = Object.fromEntries(
  COMPANY_FIELDS.map((field) => [field.key, field.label])
)

/**
 * Shows the company profile. The owner (board) or an admin can propose a change;
 * it is applied only after a user with the other role approves it.
 */
export function CompanyProfileForm({
  profile,
  canPropose,
  blockedReason,
}: {
  profile: CompanyProfile
  canPropose: boolean
  /** Why proposing is not possible right now (e.g. a change is already pending). */
  blockedReason?: string
}) {
  const router = useRouter()
  const [saving, setSaving] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const editable = canPropose && !blockedReason

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setMessage(null)
    const form = new FormData(event.currentTarget)
    const changes: Record<string, string | number> = {}
    for (const field of COMPANY_FIELDS) {
      const raw = String(form.get(field.key) ?? "").trim()
      const value = field.numeric ? Number(raw) : raw
      if (String(value) !== String(profile[field.key] ?? "")) changes[field.key] = value
    }
    if (Object.keys(changes).length === 0) {
      setMessage({ ok: false, text: "Nothing changed." })
      setSaving(false)
      return
    }
    try {
      const change = await proposeCompanyChange(changes, String(form.get("reason") ?? ""))
      const approver = change.needs_role === "board" ? "the owner (board)" : "an admin"
      setMessage({ ok: true, text: `Change submitted. It is applied when ${approver} approves it.` })
      router.refresh()
    } catch (error) {
      setMessage({ ok: false, text: error instanceof Error ? error.message : "Could not submit the change." })
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={onSubmit} className="grid gap-4 rounded-2xl border border-white/10 bg-white/[0.03] p-6 sm:grid-cols-2">
      {COMPANY_FIELDS.map((field) => {
        const empty = !String(profile[field.key] ?? "").trim()
        return (
          <label key={field.key} className={`space-y-1 ${field.area ? "sm:col-span-2" : ""}`}>
            <span className="text-xs text-zinc-400">
              {field.label}
              {field.required && <span className="text-rose-400"> *</span>}
              {field.required && empty && <span className="ml-2 text-amber-300">not set</span>}
            </span>
            {field.area ? (
              <textarea
                name={field.key}
                rows={3}
                defaultValue={String(profile[field.key] ?? "")}
                disabled={!editable}
                className={inputClass}
              />
            ) : (
              <input
                name={field.key}
                defaultValue={String(profile[field.key] ?? "")}
                disabled={!editable}
                type={field.numeric ? "number" : "text"}
                min={field.numeric ? 0 : undefined}
                step={field.numeric ? 1 : undefined}
                className={inputClass}
              />
            )}
            {field.hint && <span className="block text-xs text-zinc-500">{field.hint}</span>}
          </label>
        )
      })}
      {editable && (
        <label className="space-y-1 sm:col-span-2">
          <span className="text-xs text-zinc-400">Reason for the change (shown to the approver)</span>
          <input name="reason" maxLength={255} className={inputClass} placeholder="e.g. New GST registration" />
        </label>
      )}
      <div className="flex items-center justify-between gap-3 sm:col-span-2">
        <p className="text-xs text-zinc-500">
          {profile.updated_at
            ? `Last changed ${new Date(profile.updated_at).toLocaleString()}${profile.updated_by_email ? `, approved by ${profile.updated_by_email}` : ""}`
            : "Not completed yet."}
          {blockedReason ? ` ${blockedReason}` : ""}
        </p>
        {editable && (
          <button
            type="submit"
            disabled={saving}
            className="rounded-lg bg-lime-500 px-4 py-2 text-sm font-semibold text-black transition hover:bg-lime-400 disabled:opacity-60"
          >
            {saving ? "Submitting…" : "Submit change for approval"}
          </button>
        )}
      </div>
      {message && (
        <p className={`text-sm sm:col-span-2 ${message.ok ? "text-lime-300" : "text-rose-300"}`}>{message.text}</p>
      )}
    </form>
  )
}
