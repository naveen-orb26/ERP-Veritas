"use client"

import { useRouter } from "next/navigation"
import { useState } from "react"

import { approveCompanyChange, cancelCompanyChange, rejectCompanyChange } from "@/lib/api/company-client"
import type { CompanyProfileChangeSerializer } from "@/lib/api/generated-types"

import { COMPANY_FIELD_LABELS } from "./company-profile-form"

const ROLE_NAME: Record<string, string> = { board: "owner (board)", admin: "admin" }

function show(value: unknown) {
  return value === null || value === undefined || value === "" ? "—" : String(value)
}

/** The pending change: diff, who proposed it, and the actions this user may take. */
export function PendingCompanyChange({
  change,
  currentUserId,
  currentRole,
}: {
  change: CompanyProfileChangeSerializer
  currentUserId: number
  currentRole: string
}) {
  const router = useRouter()
  const [note, setNote] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const isProposer = change.proposed_by === currentUserId
  const canDecide = !isProposer && change.needs_role === currentRole

  async function run(action: () => Promise<unknown>) {
    setBusy(true)
    setError("")
    try {
      await action()
      router.refresh()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="rounded-2xl border border-amber-400/30 bg-amber-400/[0.06] p-5">
      <h2 className="text-base font-semibold text-amber-200">Change waiting for approval</h2>
      <p className="mt-1 text-sm text-zinc-300">
        Proposed by {change.proposed_by_email} ({ROLE_NAME[change.proposed_by_role] ?? change.proposed_by_role}) on{" "}
        {new Date(change.proposed_at).toLocaleString()}. Needs the {ROLE_NAME[change.needs_role ?? ""] ?? "other role"} to
        approve or reject it.
      </p>
      {change.reason && <p className="mt-1 text-sm text-zinc-400">Reason: {change.reason}</p>}
      <table className="mt-4 min-w-full text-sm">
        <thead className="text-left text-xs text-zinc-500">
          <tr>
            <th className="pb-2 font-medium">Field</th>
            <th className="pb-2 font-medium">Now</th>
            <th className="pb-2 font-medium">Proposed</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-white/5">
          {Object.entries(change.changes).map(([field, value]) => (
            <tr key={field}>
              <td className="py-1.5 pr-4 text-zinc-300">{COMPANY_FIELD_LABELS[field] ?? field}</td>
              <td className="py-1.5 pr-4 text-zinc-500">{show(change.previous[field])}</td>
              <td className="py-1.5 text-white">{show(value)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {canDecide && (
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <input
            value={note}
            onChange={(event) => setNote(event.target.value)}
            maxLength={255}
            placeholder="Note (optional)"
            className="min-w-[16rem] flex-1 rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-sm text-white"
          />
          <button
            type="button"
            disabled={busy}
            onClick={() => run(() => approveCompanyChange(change.id, note))}
            className="rounded-lg bg-lime-500 px-4 py-2 text-sm font-semibold text-black disabled:opacity-50"
          >
            Approve and apply
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() => run(() => rejectCompanyChange(change.id, note))}
            className="rounded-lg border border-rose-400/40 px-4 py-2 text-sm text-rose-200 disabled:opacity-50"
          >
            Reject
          </button>
        </div>
      )}
      {isProposer && (
        <div className="mt-4 flex items-center justify-between gap-3">
          <p className="text-xs text-zinc-400">
            You proposed this change; the {ROLE_NAME[change.needs_role ?? ""] ?? "other role"} must approve it from their own login.
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() => run(() => cancelCompanyChange(change.id))}
            className="rounded-lg border border-white/10 px-3 py-1.5 text-sm text-zinc-200 disabled:opacity-50"
          >
            Withdraw
          </button>
        </div>
      )}
      {!isProposer && !canDecide && (
        <p className="mt-4 text-xs text-zinc-400">
          Only the {ROLE_NAME[change.needs_role ?? ""] ?? "other role"} can approve or reject this change.
        </p>
      )}
      {error && <p className="mt-2 text-sm text-rose-300">{error}</p>}
    </section>
  )
}

/** Decided changes, newest first. */
export function CompanyChangeHistory({ changes }: { changes: CompanyProfileChangeSerializer[] }) {
  if (changes.length === 0) return null
  return (
    <section className="rounded-2xl border border-white/10 bg-white/[0.03] p-5">
      <h2 className="text-base font-semibold text-white">Change history</h2>
      <ul className="mt-3 divide-y divide-white/5 text-sm">
        {changes.map((change) => (
          <li key={change.id} className="py-2">
            <div className="flex flex-wrap justify-between gap-2">
              <span className="text-zinc-200">
                {Object.keys(change.changes).map((f) => COMPANY_FIELD_LABELS[f] ?? f).join(", ")}
              </span>
              <span
                className={`text-xs ${change.status === "APPROVED" ? "text-lime-300" : change.status === "REJECTED" ? "text-rose-300" : "text-zinc-400"}`}
              >
                {change.status_display}
              </span>
            </div>
            <div className="text-xs text-zinc-500">
              Proposed by {change.proposed_by_email} · {change.decided_by_email ? `${change.status_display.toLowerCase()} by ${change.decided_by_email}` : ""}
              {change.decided_at ? ` · ${new Date(change.decided_at).toLocaleString()}` : ""}
              {change.decision_note ? ` · “${change.decision_note}”` : ""}
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
