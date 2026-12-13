"use client"

import Link from "next/link"
import { usePathname } from "next/navigation"
import { useCallback, useEffect, useRef, useState } from "react"
import { Bell } from "lucide-react"

import { getAlertSummary, type AlertSummary } from "@/lib/api/alerts-client"

const REFRESH_MS = 60_000

export function NotificationBell() {
  const [summary, setSummary] = useState<AlertSummary | null>(null)
  const [open, setOpen] = useState(false)
  const pathname = usePathname()
  const panelRef = useRef<HTMLDivElement>(null)

  const load = useCallback(async () => {
    try {
      setSummary(await getAlertSummary())
    } catch {
      // Network hiccup: keep the last known state.
    }
  }, [])

  useEffect(() => {
    const first = setTimeout(load, 0)
    const timer = setInterval(load, REFRESH_MS)
    return () => {
      clearTimeout(first)
      clearInterval(timer)
    }
  }, [load, pathname])

  useEffect(() => {
    if (!open) return
    const close = (event: MouseEvent) => {
      if (panelRef.current && !panelRef.current.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener("mousedown", close)
    return () => document.removeEventListener("mousedown", close)
  }, [open])

  const count = summary?.open ?? 0
  const critical = (summary?.critical ?? 0) > 0

  return (
    <div className="relative" ref={panelRef}>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        title={count ? `${count} open alert${count === 1 ? "" : "s"}` : "No open alerts"}
        aria-label="Notifications"
        className="relative flex h-11 w-11 items-center justify-center rounded-2xl border border-white/10 bg-white/5 text-zinc-300 transition hover:bg-white/10"
      >
        <Bell className="h-5 w-5" />
        {count > 0 && (
          <span
            className={`absolute -right-1 -top-1 min-w-5 rounded-full px-1.5 text-center text-[11px] font-bold leading-5 text-white ${critical ? "bg-rose-600" : "bg-amber-500"}`}
          >
            {count > 99 ? "99+" : count}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 top-14 z-50 w-96 max-w-[90vw] overflow-hidden rounded-2xl border border-white/10 bg-[#0b1324] shadow-2xl">
          <div className="flex items-center justify-between border-b border-white/5 px-4 py-3">
            <span className="text-sm font-semibold text-white">Notifications</span>
            <span className="text-xs text-zinc-500">{count} open</span>
          </div>
          <ul className="max-h-96 divide-y divide-white/5 overflow-y-auto">
            {count === 0 && <li className="px-4 py-6 text-center text-sm text-zinc-500">Nothing needs attention.</li>}
            {summary?.latest.map((alert) => (
              <li key={alert.id}>
                <Link
                  href={alert.link || "/alerts"}
                  onClick={() => setOpen(false)}
                  className="block px-4 py-3 transition hover:bg-white/5"
                >
                  <div className="flex items-start gap-2">
                    <span
                      className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${alert.severity === "CRITICAL" ? "bg-rose-500" : "bg-amber-400"}`}
                    />
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-zinc-100">{alert.title}</p>
                      <p className="mt-0.5 text-xs text-zinc-400">{alert.message}</p>
                    </div>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
          <Link
            href="/alerts"
            onClick={() => setOpen(false)}
            className="block border-t border-white/5 px-4 py-3 text-center text-sm text-lime-300 hover:bg-white/5"
          >
            View all alerts
          </Link>
        </div>
      )}
    </div>
  )
}
