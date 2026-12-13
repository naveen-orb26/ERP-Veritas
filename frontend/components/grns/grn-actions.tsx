"use client"

import { useState } from "react"

import { approveGRN, cancelGRN } from "@/lib/api/grns-client"

type Props = {
  id: number
  status: string
}

export function GRNActions({ id, status }: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")

  async function run(action: () => Promise<unknown>, question: string) {
    if (!window.confirm(question)) return
    setBusy(true)
    setError("")
    try {
      await action()
      window.location.reload()
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed")
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col items-end gap-2">
      <div className="flex items-center gap-3">
        {status === "DRAFT" && (
          <button
            disabled={busy}
            onClick={() => run(() => approveGRN(id), "Approve this GRN? Every line is added to store stock and the purchase order is updated.")}
            className="rounded-xl bg-green-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
          >
            Approve &amp; add to stock
          </button>
        )}
        {(status === "DRAFT" || status === "APPROVED") && (
          <button
            disabled={busy}
            onClick={() =>
              run(
                () => cancelGRN(id),
                status === "APPROVED"
                  ? "Cancel this approved GRN? Its stock is taken back out of the store and the purchase order is reopened."
                  : "Cancel this draft GRN?",
              )
            }
            className="rounded-xl bg-red-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-60"
          >
            Cancel GRN
          </button>
        )}
      </div>
      {error && <p className="max-w-md text-right text-sm text-rose-300">{error}</p>}
    </div>
  )
}
