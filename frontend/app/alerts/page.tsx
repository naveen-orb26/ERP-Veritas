import Link from "next/link"

import { AppShell } from "@/components/layout/app-shell"
import { LocalTime } from "@/components/activity/local-time"
import { getAlerts } from "@/lib/api/alerts-server"
import { requireAuth } from "@/lib/auth/require-auth"

export const dynamic = "force-dynamic"

const PAGE_SIZE = 50

const TABS = [
  { status: "OPEN", label: "Open" },
  { status: "RESOLVED", label: "Resolved" },
  { status: "", label: "All" },
]

function first(value: string | string[] | undefined) {
  return typeof value === "string" ? value : ""
}

export default async function AlertsPage({
  searchParams,
}: {
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>
}) {
  const user = await requireAuth()
  const params = await searchParams
  const status = params.status === undefined ? "OPEN" : first(params.status)
  const page = Math.max(1, Number.parseInt(first(params.page) || "1", 10) || 1)
  const alerts = await getAlerts({ status, page: String(page) })
  const totalPages = Math.max(1, Math.ceil(alerts.count / PAGE_SIZE))
  const href = (nextStatus: string, nextPage = 1) =>
    `/alerts?status=${nextStatus}${nextPage > 1 ? `&page=${nextPage}` : ""}`

  return (
    <AppShell user={user}>
      <div className="space-y-6 p-8 text-white">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Alerts</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Low stock and shortages. An alert stays open until the stock comes in; it then closes by itself and its history is kept.
          </p>
        </div>

        <div className="flex gap-2">
          {TABS.map((tab) => (
            <Link
              key={tab.label}
              href={href(tab.status)}
              className={`rounded-lg px-4 py-2 text-sm ${status === tab.status ? "bg-lime-500 font-semibold text-black" : "border border-white/10 text-zinc-300 hover:bg-white/5"}`}
            >
              {tab.label}
            </Link>
          ))}
        </div>

        <ul className="space-y-3">
          {alerts.results.length === 0 && (
            <li className="rounded-2xl border border-white/10 p-10 text-center text-zinc-500">No alerts here.</li>
          )}
          {alerts.results.map((alert) => (
            <li key={alert.id} className="rounded-2xl border border-white/10 bg-white/[0.03] p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        alert.status === "RESOLVED"
                          ? "bg-zinc-500/20 text-zinc-300"
                          : alert.severity === "CRITICAL"
                            ? "bg-rose-500/15 text-rose-300"
                            : "bg-amber-500/15 text-amber-300"
                      }`}
                    >
                      {alert.status === "RESOLVED" ? "Resolved" : alert.severity === "CRITICAL" ? "Critical" : "Warning"}
                    </span>
                    <span className="text-xs text-zinc-500">{alert.kind_label}</span>
                  </div>
                  <p className="mt-2 font-semibold text-zinc-100">
                    {alert.link ? (
                      <Link href={alert.link} className="hover:text-lime-300 hover:underline">
                        {alert.title}
                      </Link>
                    ) : (
                      alert.title
                    )}
                  </p>
                  <p className="mt-1 text-sm text-zinc-400">{alert.message}</p>
                  {alert.resolution && <p className="mt-1 text-sm text-lime-300/80">{alert.resolution}</p>}
                </div>
                <div className="text-right text-xs text-zinc-500">
                  <div>
                    Opened <LocalTime iso={alert.opened_at} />
                  </div>
                  {alert.resolved_at && (
                    <div>
                      Closed <LocalTime iso={alert.resolved_at} />
                    </div>
                  )}
                </div>
              </div>
              {alert.events.length > 1 && (
                <details className="mt-3">
                  <summary className="cursor-pointer text-xs text-zinc-400">History ({alert.events.length})</summary>
                  <ul className="mt-2 space-y-1 border-l border-white/10 pl-3 text-xs text-zinc-400">
                    {alert.events.map((event, index) => (
                      <li key={index}>
                        <span className="text-zinc-500">
                          <LocalTime iso={event.at} />
                        </span>{" "}
                        — {event.text}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </li>
          ))}
        </ul>

        {totalPages > 1 && (
          <div className="flex justify-end gap-2">
            {page > 1 && (
              <Link href={href(status, page - 1)} className="rounded-lg border border-white/10 px-4 py-2 text-sm text-zinc-300">
                Previous
              </Link>
            )}
            {page < totalPages && (
              <Link href={href(status, page + 1)} className="rounded-lg border border-white/10 px-4 py-2 text-sm text-zinc-300">
                Next
              </Link>
            )}
          </div>
        )}
      </div>
    </AppShell>
  )
}
