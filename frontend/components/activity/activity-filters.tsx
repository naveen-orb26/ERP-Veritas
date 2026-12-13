"use client"

import { useRouter } from "next/navigation"
import { FormEvent } from "react"

import type { ActivityLogFacets } from "@/lib/api/activity-log-server"

export interface ActivityFilterValues {
  module: string
  action: string
  user: string
  q: string
  from: string
  to: string
}

const inputClass =
  "w-full rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-sm text-white placeholder:text-zinc-500 focus:border-lime-400/60 focus:outline-none"

export function ActivityFilters({
  facets,
  values,
}: {
  facets: ActivityLogFacets
  values: ActivityFilterValues
}) {
  const router = useRouter()

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const params = new URLSearchParams()
    for (const key of ["module", "action", "user", "q", "from", "to"]) {
      const value = String(form.get(key) ?? "").trim()
      if (value) params.set(key, value)
    }
    // Days are interpreted in the viewer's own time zone.
    if (params.has("from") || params.has("to")) {
      params.set("tzo", String(new Date().getTimezoneOffset()))
    }
    router.push(`/activity${params.size ? `?${params.toString()}` : ""}`)
  }

  return (
    <form
      onSubmit={onSubmit}
      className="grid gap-3 rounded-2xl border border-white/10 bg-white/[0.03] p-4 sm:grid-cols-2 lg:grid-cols-7"
    >
      <label className="space-y-1 lg:col-span-2">
        <span className="text-xs text-zinc-400">Search</span>
        <input
          name="q"
          defaultValue={values.q}
          placeholder="Order, dispatch, text…"
          className={inputClass}
        />
      </label>
      <label className="space-y-1">
        <span className="text-xs text-zinc-400">Module</span>
        <select name="module" defaultValue={values.module} className={inputClass}>
          <option value="">All modules</option>
          {facets.modules.map((module) => (
            <option key={module} value={module}>{module}</option>
          ))}
        </select>
      </label>
      <label className="space-y-1">
        <span className="text-xs text-zinc-400">Action</span>
        <select name="action" defaultValue={values.action} className={inputClass}>
          <option value="">All actions</option>
          {facets.actions.map((action) => (
            <option key={action.value} value={action.value}>{action.label}</option>
          ))}
        </select>
      </label>
      <label className="space-y-1">
        <span className="text-xs text-zinc-400">User</span>
        <select name="user" defaultValue={values.user} className={inputClass}>
          <option value="">Everyone</option>
          {facets.users.map((user) => (
            <option key={user.id} value={String(user.id)}>{user.email}</option>
          ))}
        </select>
      </label>
      <label className="space-y-1">
        <span className="text-xs text-zinc-400">From</span>
        <input type="date" name="from" defaultValue={values.from} className={inputClass} />
      </label>
      <label className="space-y-1">
        <span className="text-xs text-zinc-400">To</span>
        <input type="date" name="to" defaultValue={values.to} className={inputClass} />
      </label>
      <div className="flex items-end gap-2 sm:col-span-2 lg:col-span-7 lg:justify-end">
        <button
          type="button"
          onClick={() => router.push("/activity")}
          className="rounded-lg border border-white/10 px-4 py-2 text-sm text-zinc-300 transition hover:bg-white/5"
        >
          Clear
        </button>
        <button
          type="submit"
          className="rounded-lg bg-lime-500 px-4 py-2 text-sm font-semibold text-black transition hover:bg-lime-400"
        >
          Apply filters
        </button>
      </div>
    </form>
  )
}
