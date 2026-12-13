import Link from "next/link"

import { AppShell } from "@/components/layout/app-shell"
import { ActivityFilters } from "@/components/activity/activity-filters"
import { LocalTime } from "@/components/activity/local-time"
import {
  getActivityLogFacets,
  getActivityLogs,
} from "@/lib/api/activity-log-server"
import { requireRole } from "@/lib/auth/require-auth"
import { roleLabel, type Role } from "@/lib/auth/roles"

export const dynamic = "force-dynamic"

const PAGE_SIZE = 50

// Module key (ActivityLog.module) -> detail route for its reference_id.
const RECORD_ROUTES: Record<string, string> = {
  SalesOrder: "/sales",
  Customer: "/customers",
  Product: "/products",
  DevelopmentSample: "/development-samples",
  Vendor: "/vendors",
  RawMaterial: "/raw-materials",
  MaterialSource: "/material-sources",
  PurchaseOrder: "/purchase-orders",
  GRN: "/grns",
  ProductionRequest: "/production/requests",
  JobCard: "/production/job-cards",
  ProductionBatch: "/production/batches",
  Inspection: "/inspection",
  Packet: "/packing/packets",
  FinishedStock: "/stock",
  StockRework: "/stock/rework",
  Dispatch: "/dispatch",
}

const ACTION_STYLES: Record<string, string> = {
  CREATE: "bg-emerald-500/15 text-emerald-300",
  UPDATE: "bg-sky-500/15 text-sky-300",
  DELETE: "bg-rose-500/15 text-rose-300",
  CANCEL: "bg-rose-500/15 text-rose-300",
  APPROVE: "bg-lime-500/15 text-lime-300",
  STATUS_CHANGE: "bg-amber-500/15 text-amber-300",
  LOGIN: "bg-zinc-500/20 text-zinc-300",
  LOGOUT: "bg-zinc-500/20 text-zinc-300",
}

function first(value: string | string[] | undefined) {
  return typeof value === "string" ? value : ""
}

// "2026-12-13" + browser offset (minutes, as Date.getTimezoneOffset) ->
// an ISO bound in the viewer's own time zone.
function dayBound(day: string, tzo: string, end: boolean) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) return ""
  const minutes = Number.parseInt(tzo, 10)
  const clock = end ? "T23:59:59.999" : "T00:00:00"
  if (Number.isNaN(minutes)) return `${day}${clock}`
  const east = -minutes
  const sign = east >= 0 ? "+" : "-"
  const abs = Math.abs(east)
  const hh = String(Math.floor(abs / 60)).padStart(2, "0")
  const mm = String(abs % 60).padStart(2, "0")
  return `${day}${clock}${sign}${hh}:${mm}`
}

export default async function ActivityLogPage({
  searchParams,
}: {
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>
}) {
  const user = await requireRole("board")
  const params = await searchParams

  const values = {
    module: first(params.module),
    action: first(params.action),
    user: first(params.user),
    q: first(params.q),
    from: first(params.from),
    to: first(params.to),
  }
  const tzo = first(params.tzo)
  const page = Math.max(1, Number.parseInt(first(params.page) || "1", 10) || 1)

  const [logs, facets] = await Promise.all([
    getActivityLogs({
      module: values.module,
      action: values.action,
      user: values.user,
      q: values.q,
      date_from: values.from ? dayBound(values.from, tzo, false) : "",
      date_to: values.to ? dayBound(values.to, tzo, true) : "",
      page: String(page),
      page_size: String(PAGE_SIZE),
    }),
    getActivityLogFacets(),
  ])

  const totalPages = Math.max(1, Math.ceil(logs.count / PAGE_SIZE))
  const pageHref = (target: number) => {
    const next = new URLSearchParams()
    for (const [key, value] of Object.entries({ ...values, tzo })) {
      if (value) next.set(key, value)
    }
    if (target > 1) next.set("page", String(target))
    return `/activity${next.size ? `?${next.toString()}` : ""}`
  }

  return (
    <AppShell user={user}>
      <div className="space-y-6 p-8 text-white">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-white">Activity Log</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Every change made in the ERP: who did it, when, from where, and what changed.
            Visible to board and admin only.
          </p>
        </div>

        <ActivityFilters facets={facets} values={values} />

        <div className="flex items-center justify-between text-sm text-zinc-400">
          <span>
            {logs.count.toLocaleString()} {logs.count === 1 ? "entry" : "entries"}
          </span>
          {totalPages > 1 && (
            <span>
              Page {page} of {totalPages}
            </span>
          )}
        </div>

        <div className="overflow-x-auto rounded-2xl border border-white/10">
          <table className="min-w-full divide-y divide-white/10 text-sm">
            <thead className="bg-white/[0.03] text-left text-xs uppercase tracking-wide text-zinc-400">
              <tr>
                <th className="px-4 py-3 font-medium">When</th>
                <th className="px-4 py-3 font-medium">User</th>
                <th className="px-4 py-3 font-medium">Action</th>
                <th className="px-4 py-3 font-medium">Module</th>
                <th className="px-4 py-3 font-medium">Details</th>
                <th className="px-4 py-3 font-medium">IP</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {logs.results.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-zinc-500">
                    No activity matches these filters.
                  </td>
                </tr>
              )}
              {logs.results.map((entry) => {
                const route = RECORD_ROUTES[entry.module]
                const linkable = route && /^\d+$/.test(entry.reference_id)
                return (
                  <tr key={entry.id} className="align-top hover:bg-white/[0.02]">
                    <td className="whitespace-nowrap px-4 py-3 text-zinc-300">
                      <LocalTime iso={entry.timestamp} />
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <div className="text-zinc-200">{entry.user_email ?? "Unknown / signed out"}</div>
                      {entry.user_role && (
                        <div className="text-xs text-zinc-500">{roleLabel(entry.user_role as Role)}</div>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <span
                        className={`rounded-full px-2.5 py-1 text-xs font-medium ${ACTION_STYLES[entry.action] ?? "bg-zinc-500/20 text-zinc-300"}`}
                      >
                        {entry.action_label}
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-zinc-300">
                      {linkable ? (
                        <Link href={`${route}/${entry.reference_id}`} className="text-lime-300 hover:underline">
                          {entry.module} #{entry.reference_id}
                        </Link>
                      ) : (
                        <span>
                          {entry.module}
                          {entry.reference_id && entry.reference_id !== "-" ? ` #${entry.reference_id}` : ""}
                        </span>
                      )}
                    </td>
                    <td className="max-w-xl px-4 py-3 text-zinc-300">
                      <p className="whitespace-pre-wrap break-words">{entry.description}</p>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-zinc-500">
                      {entry.ip_address ?? "—"}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>

        {totalPages > 1 && (
          <div className="flex justify-end gap-2">
            {page > 1 && (
              <Link
                href={pageHref(page - 1)}
                className="rounded-lg border border-white/10 px-4 py-2 text-sm text-zinc-300 hover:bg-white/5"
              >
                Previous
              </Link>
            )}
            {page < totalPages && (
              <Link
                href={pageHref(page + 1)}
                className="rounded-lg border border-white/10 px-4 py-2 text-sm text-zinc-300 hover:bg-white/5"
              >
                Next
              </Link>
            )}
          </div>
        )}
      </div>
    </AppShell>
  )
}
