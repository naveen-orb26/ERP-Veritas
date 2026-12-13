"use client"
import type { BatchDetail } from "@/lib/api/production-types"

import { errorMessage } from "@/lib/error-message"

import React, { useState } from "react"
import Link from "next/link"
import { useRouter } from "next/navigation"

import {
  startStage,
  completeStage,
} from "@/lib/api/stages-client"

type Props = {
  batch: BatchDetail
}

export default function ActionCard({
  batch,
}: Props) {

  const router = useRouter()
  const [actionError, setActionError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const isFrozen = Boolean(batch.is_frozen)

  const activeStage = batch.stages.find(
    (stage) =>
      stage.status === "IN_PROGRESS"
  )

  const pendingStage = batch.stages.find(
    (stage) =>
      stage.status === "PENDING"
  )

  async function handleStart() {
    if (batch.is_frozen || isSubmitting) return
    setIsSubmitting(true)
    setActionError(null)

    try {
      await startStage(batch.id)
      router.refresh()
    } catch (err) {
      let msg = "Failed to start stage"
      try {
        const parsed = JSON.parse(errorMessage(err))
        msg = parsed.detail || errorMessage(err)
      } catch {
        msg = errorMessage(err) || msg
      }
      setActionError(msg)
      router.refresh()
    } finally {
      setIsSubmitting(false)
    }
  }

  async function handleComplete() {
    if (batch.is_frozen || isSubmitting) return
    setIsSubmitting(true)
    setActionError(null)

    try {
      await completeStage(batch.id)
      router.refresh()
    } catch (err) {
      let msg = "Failed to complete stage"
      try {
        const parsed = JSON.parse(errorMessage(err))
        msg = parsed.detail || errorMessage(err)
      } catch {
        msg = errorMessage(err) || msg
      }
      setActionError(msg)
      router.refresh()
    } finally {
      setIsSubmitting(false)
    }
  }

  return (

    <div
      className="
        mt-6
        rounded-xl
        border
        border-zinc-800
        bg-zinc-900
        p-6
      "
    >

      <div className="flex items-center justify-between mb-5">
        <h2 className="text-xl font-semibold">Workflow Action</h2>
        {isFrozen && (
          <span className="inline-flex items-center gap-1.5 rounded-md border border-cyan-500/40 bg-cyan-950/40 px-2.5 py-1 text-xs font-semibold text-cyan-300">
            ❄ Batch Frozen
          </span>
        )}
      </div>

      {actionError && (
        <div className="mb-5 flex items-center justify-between rounded-lg border border-red-800 bg-red-950/60 p-3 text-xs text-red-200">
          <p>{actionError}</p>
          <button
            type="button"
            onClick={() => setActionError(null)}
            className="text-red-400 hover:text-white"
          >
            ✕ Dismiss
          </button>
        </div>
      )}

      {isFrozen ? (
        <div className="space-y-4">
          <div className="rounded-lg border border-cyan-800/60 bg-cyan-950/30 p-4">
            <div className="flex items-start gap-3">
              <span className="text-xl">❄</span>
              <div className="space-y-1">
                <h4 className="text-sm font-semibold text-cyan-300">
                  Batch Execution Frozen
                </h4>
                <p className="text-xs text-zinc-300 leading-relaxed">
                  This batch is frozen. Production stage progression is disabled until the parent Sales Order Line is reopened.
                </p>
                {batch.frozen_reason && (
                  <p className="text-xs text-zinc-400 mt-2">
                    <span className="text-zinc-500 font-medium">Reason:</span>{" "}
                    <span className="italic text-zinc-300">{batch.frozen_reason}</span>
                  </p>
                )}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              disabled
              className="cursor-not-allowed rounded-lg border border-zinc-700 bg-zinc-800/50 px-6 py-3 font-medium text-zinc-500"
              title="Stage progression is disabled for frozen batches"
            >
              Stage Progression Disabled
            </button>

            {batch.sales_order_id ? (
              <Link
                href={`/sales/${batch.sales_order_id}`}
                className="inline-flex items-center rounded-lg bg-cyan-700 px-5 py-3 text-sm font-semibold text-white hover:bg-cyan-600 transition"
              >
                Go to Parent Sales Order →
              </Link>
            ) : (
              <Link
                href={`/production/job-cards/${batch.production}`}
                className="inline-flex items-center rounded-lg border border-zinc-700 bg-zinc-800 px-5 py-3 text-sm font-medium text-zinc-300 hover:bg-zinc-700 transition"
              >
                Go to Parent Job Card →
              </Link>
            )}
          </div>
        </div>
      ) : batch.status ===
        "PRODUCTION_COMPLETE"

        ? (

          <>

            <p
              className="
                mb-6
                text-zinc-400
              "
            >

              Production has been completed.

              Inspection can now begin.

            </p>

            <Link

              href={`/inspection/create?batch=${batch.id}`}
              
              className="
                inline-flex
                rounded-lg
                bg-green-600
                px-6
                py-3
                font-medium
                hover:bg-green-700
              "
            >

              Proceed to Inspection

            </Link>

          </>

        )

        : batch.status === "INSPECTION_COMPLETE" ? (

          <>

            <p
              className="
                mb-6
                text-zinc-400
              "
            >

              Quality inspection has been completed. Ready for packet generation and packaging.

            </p>

            <div className="flex flex-wrap gap-3">

              <Link

                href={`/packing/packets/create?batch=${batch.id}`}

                className="
                  inline-flex
                  items-center
                  rounded-lg
                  bg-lime-400
                  px-6
                  py-3
                  font-semibold
                  text-black
                  hover:bg-lime-300
                  transition-colors
                "
              >

                Proceed to Packing (Generate Packets) →

              </Link>

              {batch.inspection?.detail?.id && (

                <Link

                  href={`/inspection/${batch.inspection.detail.id}`}

                  className="
                    inline-flex
                    items-center
                    rounded-lg
                    border
                    border-zinc-700
                    bg-zinc-800
                    px-5
                    py-3
                    font-medium
                    text-zinc-200
                    hover:bg-zinc-700
                    transition-colors
                  "
                >

                  View Inspection Details

                </Link>

              )}

            </div>

          </>

        )

        : batch.status === "PACKING_COMPLETE" ? (

          <>

            <p
              className="
                mb-6
                text-zinc-400
              "
            >

              Packing is 100% complete. Packets are in finished stock and ready for dispatch.

            </p>

            <div className="flex flex-wrap gap-3">

              <Link

                href="/packing/packets"

                className="
                  inline-flex
                  items-center
                  rounded-lg
                  bg-lime-400
                  px-6
                  py-3
                  font-semibold
                  text-black
                  hover:bg-lime-300
                  transition-colors
                "
              >

                View Packets →

              </Link>

              <Link

                href="/dispatch"

                className="
                  inline-flex
                  items-center
                  rounded-lg
                  border
                  border-zinc-700
                  bg-zinc-800
                  px-5
                  py-3
                  font-medium
                  text-zinc-200
                  hover:bg-zinc-700
                  transition-colors
                "
              >

                Proceed to Dispatch →

              </Link>

            </div>

          </>

        )

        : activeStage ? (

          <>

            <p
              className="
                mb-2
                text-zinc-400
              "
            >
              Current Stage
            </p>

            <p
              className="
                mb-6
                text-lg
                font-semibold
              "
            >
              {activeStage.stage_name}
            </p>

            <button

              onClick={handleComplete}

              className="
                rounded-lg
                bg-green-600
                px-6
                py-3
                font-medium
                hover:bg-green-700
              "

            >

              Complete {activeStage.stage_name}

            </button>

          </>

        )

        : pendingStage ? (

          <>

            <p
              className="
                mb-2
                text-zinc-400
              "
            >
              Next Stage
            </p>

            <p
              className="
                mb-6
                text-lg
                font-semibold
              "
            >
              {pendingStage.stage_name}
            </p>

            <button

              onClick={handleStart}

              className="
                rounded-lg
                bg-blue-600
                px-6
                py-3
                font-medium
                hover:bg-blue-700
              "

            >

              Start {pendingStage.stage_name}

            </button>

          </>

        ) : (

          <p>

            Workflow completed.

          </p>

        )

      }

    </div>

  )

}