"use client"

import Link from "next/link"
import { ShieldAlert } from "lucide-react"

import { getNavigationGroups } from "@/components/layout/sidebar"
import { canDecide, roleLabel, type Role } from "@/lib/auth/roles"

const ROLE_SUMMARY: Record<string, string> = {
  staff:
    "Record production, inspection, packing, stock handling, dispatch and goods receipts. Prices and company statistics are not shown for your role.",
  manager:
    "Run operations and make the decisions: orders and prices, approvals, customer decisions, purchasing and Tally invoice drafts. Company statistics are available to the board.",
}

export function RoleWorkspace({
  email,
  role,
  denied,
}: {
  email: string
  role: string
  denied?: string
}) {
  const groups = getNavigationGroups(role)
    .map((group) => ({ ...group, items: group.items.filter((item) => item.href !== "/") }))
    .filter((group) => group.items.length > 0)

  return (
    <div className="space-y-8">
      {denied && (
        <div className="flex items-start gap-3 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" />
          <p>
            That page needs the {roleLabel(denied as Role)} role or higher. Ask a manager if you need a change made there.
          </p>
        </div>
      )}

      <div>
        <h1 className="text-2xl font-bold tracking-tight text-white">Welcome back</h1>
        <p className="mt-1 text-sm text-zinc-400">
          {email} · <span className="text-lime-400">{roleLabel(role)}</span>
        </p>
        <p className="mt-3 max-w-3xl text-sm text-zinc-400">
          {ROLE_SUMMARY[role] ??
            (canDecide(role) ? ROLE_SUMMARY.manager : ROLE_SUMMARY.staff)}
        </p>
      </div>

      <div className="grid gap-6 md:grid-cols-2 2xl:grid-cols-3">
        {groups.map((group) => (
          <section
            key={group.section}
            className="rounded-2xl border border-white/5 bg-white/[0.02] p-5"
          >
            <h2 className="mb-3 text-xs font-semibold uppercase tracking-wider text-zinc-500">
              {group.section}
            </h2>
            <div className="grid gap-2">
              {group.items.map((item) => {
                const Icon = item.icon
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm text-zinc-300 transition hover:bg-white/5 hover:text-white"
                  >
                    <Icon className="h-4 w-4 text-lime-400" />
                    {item.title}
                  </Link>
                )
              })}
            </div>
          </section>
        ))}
      </div>
    </div>
  )
}
