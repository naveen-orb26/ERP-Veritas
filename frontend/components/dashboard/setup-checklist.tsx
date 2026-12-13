import Link from "next/link"

import type { SetupStatus } from "@/lib/api/company-server"

const ROLE_NAME: Record<string, string> = { board: "owner (board)", admin: "admin" }

/** Shown to the owner and admin until the setup data is complete. */
export function SetupChecklist({ status, currentRole }: { status: SetupStatus; currentRole: string }) {
  const open = status.items.filter((item) => !item.done)
  const pending = status.pending_company_change
  if (open.length === 0 && !pending) return null
  const waitingOnMe = pending && pending.proposed_by_role !== currentRole

  return (
    <section className="rounded-2xl border border-amber-400/30 bg-amber-400/[0.06] p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-base font-semibold text-amber-200">Setup before real use</h2>
        <span className="text-xs text-zinc-400">
          {status.items.length - open.length} of {status.items.length} done
        </span>
      </div>
      {pending && (
        <p className="mt-2 text-sm text-zinc-200">
          A company profile change from {pending.proposed_by} is waiting for the{" "}
          {ROLE_NAME[pending.proposed_by_role === "board" ? "admin" : "board"]}.{" "}
          <Link href="/settings/company" className="text-sky-300 hover:underline">
            {waitingOnMe ? "Review it" : "View it"}
          </Link>
        </p>
      )}
      <ul className="mt-3 space-y-2 text-sm">
        {status.items.map((item) => (
          <li key={item.key} className="flex flex-wrap items-baseline gap-x-2">
            <span aria-hidden className={item.done ? "text-lime-300" : "text-amber-300"}>
              {item.done ? "✓" : "○"}
            </span>
            <span className={item.done ? "text-zinc-400" : "text-zinc-100"}>{item.title}</span>
            {!item.done && (
              <>
                <span className="text-xs text-zinc-400">{item.detail}</span>
                <Link href={item.link} className="text-xs text-sky-300 hover:underline">
                  Fix
                </Link>
              </>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}
