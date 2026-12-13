"use client"
import type { ProductionListSerializer, SalesOrderOverviewLineSerializer } from "@/lib/api/generated-types"

import { errorMessage } from "@/lib/error-message"

import React, { useEffect, useState, useCallback } from "react"
import Link from "next/link"
import StatusBadge from "@/components/common/status-badge"
import {
  getOrderLineReconciliation,
  resolveOrderShortage,
  getJobCardsForSalesLine,
  type OrderLineReconciliation,
} from "@/lib/api/sales"

interface ShortageDecisionCardProps {
  line: SalesOrderOverviewLineSerializer
  onResolved?: () => void
}

export default function ShortageDecisionCard({
  line,
  onResolved,
}: ShortageDecisionCardProps) {
  const [reconciliation, setReconciliation] =
    useState<OrderLineReconciliation | null>(null)
  const [loadingReconciliation, setLoadingReconciliation] = useState(true)
  const [reconciliationError, setReconciliationError] = useState<string | null>(
    null
  )

  // Recovery Job Cards history
  const [recoveryJobCards, setRecoveryJobCards] = useState<ProductionListSerializer[]>([])
  const [, setLoadingJobCards] = useState(false)

  // Action dialog states
  const [activeModal, setActiveModal] = useState<
    "WAIVE" | "RECOVERY" | "CLOSE" | "REOPEN" | null
  >(null)

  // Form states
  const [customerRef, setCustomerRef] = useState("")
  const [waiverNotes, setWaiverNotes] = useState("")
  const [waivedQty, setWaivedQty] = useState<number>(0)

  const [recoveryQty, setRecoveryQty] = useState<number>(0)
  const [parentJobCardId, setParentJobCardId] = useState<number | undefined>(
    undefined
  )
  const [lineJobCards, setLineJobCards] = useState<ProductionListSerializer[]>([])
  const [recoveryRemarks, setRecoveryRemarks] = useState("")

  const [closeReason, setCloseReason] = useState("")
  const [reopenReason, setReopenReason] = useState("")

  // Submission feedback
  const [submitting, setSubmitting] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)
  const [actionSuccess, setActionSuccess] = useState<string | null>(null)
  const [createdJobCard, setCreatedJobCard] = useState<{
    id: number
    number: string
    quantity: number
  } | null>(null)

  // Load reconciliation data
  const loadReconciliation = useCallback(async () => {
    setLoadingReconciliation(true)
    setReconciliationError(null)
    try {
      const data = await getOrderLineReconciliation(line.id)
      setReconciliation(data)
      setWaivedQty(data.commercial_shortage_quantity || 0)
      setRecoveryQty(data.outstanding_unproduced_quantity || 0)
    } catch (err) {
      setReconciliationError(
        errorMessage(err) || "Failed to load shortage reconciliation"
      )
    } finally {
      setLoadingReconciliation(false)
    }
  }, [line.id])

  // Load line job cards (for parent selection & recovery history)
  const loadJobCards = useCallback(async () => {
    setLoadingJobCards(true)
    try {
      const cards = await getJobCardsForSalesLine(line.id)
      setLineJobCards(cards)
      const recoveries = cards.filter((c) => c.is_shortage_recovery)
      setRecoveryJobCards(recoveries)
      if (cards.length > 0 && !parentJobCardId) {
        setParentJobCardId(cards[0].id)
      }
    } catch {
      // Non-fatal, recovery history remains empty
    } finally {
      setLoadingJobCards(false)
    }
  }, [line.id, parentJobCardId])

  useEffect(() => {
    // Deferred so no state is set synchronously in the effect; cancelled if deps change.
    const timer = setTimeout(() => {
      loadReconciliation()
      loadJobCards()
      }, 0)
    return () => clearTimeout(timer)
  }, [loadReconciliation, loadJobCards])

  // Handlers for decisions
  async function handleWaiveSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!customerRef.trim()) {
      setActionError("Customer approval reference is mandatory.")
      return
    }
    if (!waiverNotes.trim()) {
      setActionError("Business reason / approval notes are mandatory.")
      return
    }
    if (!waivedQty || waivedQty <= 0) {
      setActionError("Waived quantity must be greater than zero.")
      return
    }
    const maxShortage = reconciliation?.commercial_shortage_quantity || 0
    if (waivedQty > maxShortage) {
      setActionError(
        `Waived quantity (${waivedQty}) cannot exceed actual shortage (${maxShortage}).`
      )
      return
    }

    setSubmitting(true)
    setActionError(null)
    try {
      const res = await resolveOrderShortage(line.id, {
        decision: "WAIVE_SHORTAGE",
        customer_approval_ref: customerRef.trim(),
        notes: waiverNotes.trim(),
        waived_quantity: Number(waivedQty),
      })
      setActionSuccess(
        res.detail || "Commercial shortage waiver approved successfully."
      )
      setActiveModal(null)
      await loadReconciliation()
      if (onResolved) onResolved()
    } catch (err) {
      setActionError(errorMessage(err) || "Failed to approve shortage waiver.")
    } finally {
      setSubmitting(false)
    }
  }

  async function handleRecoverySubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!recoveryQty || recoveryQty <= 0) {
      setActionError("Recovery planned quantity must be greater than zero.")
      return
    }
    const maxOutstanding =
      reconciliation?.outstanding_unproduced_quantity || 0
    if (recoveryQty > maxOutstanding) {
      setActionError(
        `Recovery quantity (${recoveryQty}) cannot exceed outstanding shortage (${maxOutstanding}).`
      )
      return
    }

    setSubmitting(true)
    setActionError(null)
    try {
      const res = await resolveOrderShortage(line.id, {
        decision: "CREATE_SHORTAGE_RECOVERY",
        planned_quantity: Number(recoveryQty),
        parent_job_card_id: parentJobCardId || undefined,
        remarks: recoveryRemarks.trim() || undefined,
      })
      setActionSuccess(
        res.detail ||
          `Shortage recovery Job Card ${res.job_card_number} created successfully.`
      )
      if (res.job_card_id && res.job_card_number) {
        setCreatedJobCard({
          id: res.job_card_id,
          number: res.job_card_number,
          quantity: res.planned_quantity || recoveryQty,
        })
      }
      setActiveModal(null)
      await loadReconciliation()
      await loadJobCards()
      if (onResolved) onResolved()
    } catch (err) {
      setActionError(errorMessage(err) || "Failed to create recovery Job Card.")
    } finally {
      setSubmitting(false)
    }
  }

  async function handleCloseSubmit(e: React.FormEvent) {
    e.preventDefault()
    if (!closeReason.trim()) {
      setActionError("Closure reason is mandatory.")
      return
    }

    setSubmitting(true)
    setActionError(null)
    try {
      const res = await resolveOrderShortage(line.id, {
        decision: "CLOSE_PRODUCTION",
        reason: closeReason.trim(),
      })
      setActionSuccess(
        res.detail || "Production explicitly closed for this order line."
      )
      setActiveModal(null)
      await loadReconciliation()
      if (onResolved) onResolved()
    } catch (err) {
      setActionError(errorMessage(err) || "Failed to close production.")
    } finally {
      setSubmitting(false)
    }
  }

  async function handleReopenSubmit(e: React.FormEvent) {
    e.preventDefault()
    setSubmitting(true)
    setActionError(null)
    try {
      const res = await resolveOrderShortage(line.id, {
        decision: "REOPEN_PRODUCTION",
        reason: reopenReason.trim() || undefined,
      })
      setActionSuccess(
        res.detail || "Production reopened successfully for this order line."
      )
      setActiveModal(null)
      await loadReconciliation()
      if (onResolved) onResolved()
    } catch (err) {
      setActionError(errorMessage(err) || "Failed to reopen production.")
    } finally {
      setSubmitting(false)
    }
  }

  // Determine actions available from the backend response
  const availableActions = reconciliation?.available_actions || []

  const isShortageWaived =
    line.is_shortage_waived ||
    reconciliation?.fulfilment_status === "SHORTAGE_WAIVED"
  const isProductionClosed = line.is_production_closed

  const canWaive = availableActions.includes("WAIVE_SHORTAGE")
  const canRecover = availableActions.includes("CREATE_SHORTAGE_RECOVERY")
  const canClose = availableActions.includes("CLOSE_PRODUCTION")
  const canReopen =
    availableActions.includes("REOPEN_PRODUCTION") ||
    (Boolean(isProductionClosed) && !isShortageWaived)

  const hasActions = availableActions.length > 0 || canReopen

  // If there are no available actions, no historical waiver, no production closure,
  // and no commercial shortage, we omit the card to keep the view clean.
  const hasShortageCondition =
    (reconciliation?.commercial_shortage_quantity ?? 0) > 0 ||
    (reconciliation?.outstanding_unproduced_quantity ?? 0) > 0 ||
    reconciliation?.fulfilment_status === "SHORTAGE_PENDING_APPROVAL" ||
    isShortageWaived ||
    isProductionClosed ||
    recoveryJobCards.length > 0

  if (!loadingReconciliation && !hasActions && !hasShortageCondition) {
    return null
  }

  return (
    <div className="mt-4 rounded-xl border border-zinc-800 bg-zinc-950/80 p-5 text-white">
      {/* HEADER & STATUS */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between border-b border-zinc-800/80 pb-3">
        <div className="flex items-center gap-3">
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-amber-500/20 text-amber-400 text-xs font-bold">
            !
          </span>
          <div>
            <h3 className="text-base font-semibold text-white">
              Shortage Reconciliation &amp; Resolution
            </h3>
            <p className="text-xs text-zinc-400">
              Commercial management and production recovery for Line #{line.sr_number || line.id}
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {reconciliation && (
            <StatusBadge status={reconciliation.fulfilment_status} />
          )}
          {isProductionClosed && (
            <span className="rounded-md border border-amber-800 bg-amber-950/60 px-2 py-1 text-xs font-medium text-amber-300">
              Production Closed
            </span>
          )}
        </div>
      </div>

      {/* FEEDBACK ALERTS */}
      {actionError && (
        <div className="mt-3 flex items-center justify-between rounded-lg border border-red-800 bg-red-950/60 p-3 text-xs text-red-200">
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

      {actionSuccess && (
        <div className="mt-3 flex flex-col gap-2 rounded-lg border border-emerald-800 bg-emerald-950/60 p-3 text-xs text-emerald-200">
          <div className="flex items-center justify-between">
            <p>{actionSuccess}</p>
            <button
              type="button"
              onClick={() => {
                setActionSuccess(null)
                setCreatedJobCard(null)
              }}
              className="text-emerald-400 hover:text-white"
            >
              ✕ Dismiss
            </button>
          </div>
          {createdJobCard && (
            <div className="mt-1 flex items-center gap-3">
              <Link
                href={`/production/job-cards/${createdJobCard.id}`}
                className="font-semibold text-emerald-300 underline underline-offset-2 hover:text-emerald-200"
              >
                View Job Card {createdJobCard.number} →
              </Link>
            </div>
          )}
        </div>
      )}

      {/* LOADING STATE */}
      {loadingReconciliation && (
        <div className="py-6 text-center text-xs text-zinc-500">
          Loading line reconciliation quantities...
        </div>
      )}

      {reconciliationError && (
        <div className="my-3 rounded-lg border border-red-900 bg-red-950/40 p-3 text-xs text-red-400">
          {reconciliationError}
        </div>
      )}

      {/* SHORTAGE QUANTITY BREAKDOWN */}
      {reconciliation && (
        <div className="mt-4">
          <p className="text-xs font-medium uppercase tracking-wider text-zinc-400 mb-2">
            Reconciliation Quantities (Units)
          </p>
          <div className="grid gap-2 sm:grid-cols-2 md:grid-cols-4 lg:grid-cols-6 text-xs">
            <div className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-3">
              <span className="text-zinc-500 block">Original Ordered</span>
              <span className="text-sm font-semibold text-zinc-200">
                {Number(reconciliation.ordered_quantity).toLocaleString()}
              </span>
              <span className="text-[10px] text-zinc-600 block mt-0.5">Immutable</span>
            </div>

            <div className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-3">
              <span className="text-zinc-500 block">Agreed Target</span>
              <span className="text-sm font-semibold text-zinc-200">
                {Number(reconciliation.agreed_fulfilment_quantity).toLocaleString()}
              </span>
              <span className="text-[10px] text-zinc-600 block mt-0.5">Contract Target</span>
            </div>

            <div className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-3">
              <span className="text-zinc-500 block">Accepted Output</span>
              <span className="text-sm font-semibold text-emerald-400">
                {Number(reconciliation.cumulative_accepted_quantity).toLocaleString()}
              </span>
              <span className="text-[10px] text-zinc-500 block mt-0.5">
                QC Passed (excl. rework)
              </span>
            </div>

            <div className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-3">
              <span className="text-zinc-500 block">In Production</span>
              <span className="text-sm font-semibold text-blue-400">
                {Number(reconciliation.active_planned_production_quantity).toLocaleString()}
              </span>
              <span className="text-[10px] text-zinc-500 block mt-0.5">
                Active Batches &amp; JCs
              </span>
            </div>

            <div className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-3">
              <span className="text-zinc-500 block">Outstanding Shortage</span>
              <span className="text-sm font-bold text-amber-400">
                {Number(reconciliation.outstanding_unproduced_quantity).toLocaleString()}
              </span>
              <span className="text-[10px] text-zinc-500 block mt-0.5">
                Needing Production
              </span>
            </div>

            <div className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-3">
              <span className="text-zinc-500 block">Commercial Shortage</span>
              <span className="text-sm font-bold text-red-400">
                {Number(reconciliation.commercial_shortage_quantity).toLocaleString()}
              </span>
              <span className="text-[10px] text-zinc-500 block mt-0.5">
                Awaiting Waiver/Recovery
              </span>
            </div>
          </div>
        </div>
      )}

      {/* APPROVED SHORTAGE WAIVER RECORD */}
      {isShortageWaived && (
        <div className="mt-4 rounded-lg border border-purple-900/60 bg-purple-950/20 p-4 text-xs">
          <div className="flex items-center gap-2 text-purple-300 font-semibold">
            <span>✓</span>
            <h4>Customer Shortage Waiver Approved</h4>
          </div>
          <div className="mt-2 grid gap-2 sm:grid-cols-3 text-zinc-400">
            <div>
              <span className="text-zinc-500">Waived Quantity:</span>{" "}
              <strong className="text-zinc-200">{line.waived_quantity} units</strong>
            </div>
            <div>
              <span className="text-zinc-500">Customer Reference:</span>{" "}
              <strong className="text-zinc-200">
                {line.shortage_waiver_customer_ref || "Recorded"}
              </strong>
            </div>
            <div>
              <span className="text-zinc-500">Effective Fulfilment Target:</span>{" "}
              <strong className="text-zinc-200">
                {reconciliation?.agreed_fulfilment_quantity
                  ? reconciliation.agreed_fulfilment_quantity - (line.waived_quantity || 0)
                  : "Adjusted"} units
              </strong>
            </div>
          </div>
          {line.shortage_waiver_notes && (
            <p className="mt-2 text-zinc-400 italic">
              Note: {line.shortage_waiver_notes}
            </p>
          )}
        </div>
      )}

      {/* PRODUCTION CLOSED RECORD */}
      {isProductionClosed && (
        <div className="mt-4 rounded-lg border border-amber-900/60 bg-amber-950/20 p-4 text-xs">
          <div className="flex items-center gap-2 text-amber-300 font-semibold">
            <span>⚠</span>
            <h4>Production Closed by Management</h4>
          </div>
          <p className="mt-1 text-zinc-400">
            Reason: <strong className="text-zinc-200">{line.production_closed_reason || "Management closure"}</strong>
          </p>
          {line.closed_batches_summary && (
            <p className="mt-1 text-zinc-500">
              Frozen batches: <span className="font-mono">{line.closed_batches_summary}</span>
            </p>
          )}
        </div>
      )}

      {/* RECOVERY HISTORY */}
      {recoveryJobCards.length > 0 && (
        <div className="mt-4 border-t border-zinc-800/80 pt-3">
          <p className="text-xs font-medium uppercase tracking-wider text-zinc-400 mb-2">
            Linked Shortage Recovery Job Cards ({recoveryJobCards.length})
          </p>
          <div className="space-y-2">
            {recoveryJobCards.map((jc) => (
              <div
                key={jc.id}
                className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between rounded-lg border border-zinc-800 bg-zinc-900/60 px-3 py-2 text-xs"
              >
                <div className="flex items-center gap-3">
                  <Link
                    href={`/production/job-cards/${jc.id}`}
                    className="font-mono font-semibold text-blue-400 hover:text-blue-300 underline"
                  >
                    {jc.job_card_number}
                  </Link>
                  <span className="text-zinc-400">
                    Planned: <strong className="text-white">{jc.planned_quantity}</strong> units
                  </span>
                  {jc.remarks && (
                    <span className="text-zinc-500 truncate max-w-xs">
                      {jc.remarks}
                    </span>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge status={jc.status} />
                  <Link
                    href={`/production/job-cards/${jc.id}`}
                    className="text-[11px] text-zinc-400 hover:text-white"
                  >
                    View →
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* AVAILABLE ACTIONS TOOLBAR */}
      {hasActions && (
        <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-zinc-800/80 pt-4">
          <span className="text-xs text-zinc-400 font-medium">Available Actions:</span>

          {canWaive && (
            <button
              type="button"
              onClick={() => {
                setActiveModal("WAIVE")
                setActionError(null)
                setActionSuccess(null)
              }}
              className="rounded-lg bg-purple-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-purple-500 transition"
            >
              Approve Customer Shortage Waiver
            </button>
          )}

          {canRecover && (
            <button
              type="button"
              onClick={() => {
                setActiveModal("RECOVERY")
                setActionError(null)
                setActionSuccess(null)
              }}
              className="rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-blue-500 transition"
            >
              Create Shortage Recovery Job Card
            </button>
          )}

          {canClose && (
            <button
              type="button"
              onClick={() => {
                setActiveModal("CLOSE")
                setActionError(null)
                setActionSuccess(null)
              }}
              className="rounded-lg border border-amber-700 bg-amber-950/40 px-4 py-2 text-xs font-medium text-amber-300 hover:bg-amber-900/40 transition"
            >
              Close In-Flight Production
            </button>
          )}

          {canReopen && (
            <button
              type="button"
              onClick={() => {
                setActiveModal("REOPEN")
                setActionError(null)
                setActionSuccess(null)
              }}
              className="rounded-lg border border-zinc-700 bg-zinc-800 px-4 py-2 text-xs font-medium text-zinc-200 hover:bg-zinc-700 transition"
            >
              Reopen Production
            </button>
          )}
        </div>
      )}

      {/* ================================================= */}
      {/* MODAL 1: CUSTOMER SHORTAGE WAIVER */}
      {/* ================================================= */}
      {activeModal === "WAIVE" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl text-white">
            <h3 className="text-xl font-bold">Approve Customer Shortage Waiver</h3>
            <p className="mt-1 text-xs text-zinc-400">
              Record formal customer agreement to accept a reduced delivery quantity for Line #{line.sr_number || line.id}.
            </p>

            <form onSubmit={handleWaiveSubmit} className="mt-5 space-y-4">
              <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3 text-xs space-y-1">
                <div className="flex justify-between">
                  <span className="text-zinc-500">Original Ordered:</span>
                  <span className="font-semibold text-zinc-300">{reconciliation?.ordered_quantity} units</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-zinc-500">Cumulative Accepted:</span>
                  <span className="font-semibold text-emerald-400">{reconciliation?.cumulative_accepted_quantity} units</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-zinc-500">Commercial Shortage:</span>
                  <span className="font-bold text-red-400">{reconciliation?.commercial_shortage_quantity} units</span>
                </div>
              </div>

              <div>
                <label className="text-xs font-medium text-zinc-400">
                  Customer PO Amendment / Approval Reference <span className="text-red-400">*</span>
                </label>
                <input
                  type="text"
                  required
                  placeholder="e.g. PO-AMD-4012, Email dated 2026-11-10"
                  value={customerRef}
                  onChange={(e) => setCustomerRef(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-xs text-white placeholder-zinc-500 focus:border-purple-500 focus:outline-none"
                />
              </div>

              <div>
                <label className="text-xs font-medium text-zinc-400">
                  Waived Quantity (Units) <span className="text-red-400">*</span>
                </label>
                <input
                  type="number"
                  required
                  min={1}
                  max={reconciliation?.commercial_shortage_quantity || 1}
                  value={waivedQty}
                  onChange={(e) => setWaivedQty(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-xs text-white focus:border-purple-500 focus:outline-none"
                />
                <span className="text-[11px] text-zinc-500 mt-1 block">
                  Capped at actual shortage ({reconciliation?.commercial_shortage_quantity || 0} units)
                </span>
              </div>

              <div>
                <label className="text-xs font-medium text-zinc-400">
                  Business Reason / Approval Notes <span className="text-red-400">*</span>
                </label>
                <textarea
                  required
                  rows={2}
                  placeholder="Customer agreed to partial delivery due to raw material constraint..."
                  value={waiverNotes}
                  onChange={(e) => setWaiverNotes(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-xs text-white placeholder-zinc-500 focus:border-purple-500 focus:outline-none"
                />
              </div>

              <p className="text-[11px] text-amber-400/90 leading-relaxed">
                ⚠ The original ordered quantity remains immutable. Approving this waiver reduces the effective delivery obligation and locks the shortage.
              </p>

              <div className="mt-5 flex justify-end gap-3">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => setActiveModal(null)}
                  className="rounded-lg border border-zinc-700 px-4 py-2 text-xs text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="rounded-lg bg-purple-600 px-5 py-2 text-xs font-semibold text-white hover:bg-purple-500 disabled:opacity-50"
                >
                  {submitting ? "Approving..." : "Confirm & Commit Waiver"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ================================================= */}
      {/* MODAL 2: CREATE SHORTAGE RECOVERY JOB CARD */}
      {/* ================================================= */}
      {activeModal === "RECOVERY" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl text-white">
            <h3 className="text-xl font-bold">Schedule Shortage Recovery Job Card</h3>
            <p className="mt-1 text-xs text-zinc-400">
              Create an additional linked manufacturing run to produce the outstanding shortage for Line #{line.sr_number || line.id}.
            </p>

            <form onSubmit={handleRecoverySubmit} className="mt-5 space-y-4">
              <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3 text-xs space-y-1">
                <div className="flex justify-between">
                  <span className="text-zinc-500">Outstanding Unproduced:</span>
                  <span className="font-bold text-amber-400">
                    {reconciliation?.outstanding_unproduced_quantity} units
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-zinc-500">Contract Target:</span>
                  <span className="text-zinc-300">{reconciliation?.agreed_fulfilment_quantity} units</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-zinc-500">Cumulative Accepted:</span>
                  <span className="text-zinc-300">{reconciliation?.cumulative_accepted_quantity} units</span>
                </div>
              </div>

              <div>
                <label className="text-xs font-medium text-zinc-400">
                  Planned Recovery Quantity (Units) <span className="text-red-400">*</span>
                </label>
                <input
                  type="number"
                  required
                  min={1}
                  max={reconciliation?.outstanding_unproduced_quantity || 1}
                  value={recoveryQty}
                  onChange={(e) => setRecoveryQty(Number(e.target.value))}
                  className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-xs text-white focus:border-blue-500 focus:outline-none"
                />
                <span className="text-[11px] text-zinc-500 mt-1 block">
                  Cannot exceed outstanding unproduced shortage ({reconciliation?.outstanding_unproduced_quantity || 0} units)
                </span>
              </div>

              {lineJobCards.length > 0 && (
                <div>
                  <label className="text-xs font-medium text-zinc-400">
                    Parent Job Card Link
                  </label>
                  <select
                    value={parentJobCardId ?? ""}
                    onChange={(e) => setParentJobCardId(e.target.value ? Number(e.target.value) : undefined)}
                    className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-xs text-white focus:border-blue-500 focus:outline-none"
                  >
                    {lineJobCards.map((jc) => (
                      <option key={jc.id} value={jc.id}>
                        {jc.job_card_number} — Planned: {jc.planned_quantity} ({jc.status})
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div>
                <label className="text-xs font-medium text-zinc-400">
                  Recovery Remarks (Optional)
                </label>
                <input
                  type="text"
                  placeholder="e.g. Yield shortfall recovery, batch 1 loss compensation"
                  value={recoveryRemarks}
                  onChange={(e) => setRecoveryRemarks(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-xs text-white placeholder-zinc-500 focus:border-blue-500 focus:outline-none"
                />
              </div>

              <p className="text-[11px] text-blue-400/90 leading-relaxed">
                ℹ Scheduling this recovery Job Card marks it with <code>is_shortage_recovery=True</code> and transitions the order line back into active manufacturing.
              </p>

              <div className="mt-5 flex justify-end gap-3">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => setActiveModal(null)}
                  className="rounded-lg border border-zinc-700 px-4 py-2 text-xs text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="rounded-lg bg-blue-600 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
                >
                  {submitting ? "Scheduling..." : "Create Recovery Job Card"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ================================================= */}
      {/* MODAL 3: CLOSE PRODUCTION */}
      {/* ================================================= */}
      {activeModal === "CLOSE" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl text-white">
            <h3 className="text-xl font-bold">Close In-Flight Production</h3>
            <p className="mt-1 text-xs text-zinc-400">
              Terminate active manufacturing for Line #{line.sr_number || line.id} to enable commercial shortage evaluation.
            </p>

            <form onSubmit={handleCloseSubmit} className="mt-5 space-y-4">
              <div className="rounded-lg border border-amber-900/60 bg-amber-950/20 p-3 text-xs text-amber-300 leading-relaxed">
                <p className="font-semibold mb-1">Operational Effects of Closure:</p>
                <ul className="list-disc list-inside space-y-1 text-zinc-400">
                  <li>All operational, uninspected batches for this line will be <strong>frozen</strong>.</li>
                  <li>Stage progress and new inspections on frozen batches will be blocked.</li>
                  <li>Cumulative shortfall will transition the line to <code>SHORTAGE_PENDING_APPROVAL</code>.</li>
                  <li>This action does <strong>not</strong> dispatch, invoice, or cancel the sales order.</li>
                </ul>
              </div>

              <div>
                <label className="text-xs font-medium text-zinc-400">
                  Closure Reason <span className="text-red-400">*</span>
                </label>
                <textarea
                  required
                  rows={2}
                  placeholder="e.g. Unsalvageable machine defect; customer accepted early production stop"
                  value={closeReason}
                  onChange={(e) => setCloseReason(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-xs text-white placeholder-zinc-500 focus:border-amber-500 focus:outline-none"
                />
              </div>

              <div className="mt-5 flex justify-end gap-3">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => setActiveModal(null)}
                  className="rounded-lg border border-zinc-700 px-4 py-2 text-xs text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="rounded-lg bg-amber-600 px-5 py-2 text-xs font-semibold text-white hover:bg-amber-500 disabled:opacity-50"
                >
                  {submitting ? "Closing..." : "Confirm & Freeze Batches"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* ================================================= */}
      {/* MODAL 4: REOPEN PRODUCTION */}
      {/* ================================================= */}
      {activeModal === "REOPEN" && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
          <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl text-white">
            <h3 className="text-xl font-bold">Reopen Production</h3>
            <p className="mt-1 text-xs text-zinc-400">
              Unfreeze operational batches for Line #{line.sr_number || line.id} and resume manufacturing.
            </p>

            <form onSubmit={handleReopenSubmit} className="mt-5 space-y-4">
              <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-3 text-xs text-zinc-400 leading-relaxed">
                <p>• Eligible frozen batches will be unfrozen and returned to active production.</p>
                <p>• Reopening will be rejected by the backend if a shortage waiver or recovery Job Card was already created.</p>
              </div>

              <div>
                <label className="text-xs font-medium text-zinc-400">
                  Reopening Reason (Optional)
                </label>
                <input
                  type="text"
                  placeholder="e.g. Raw material re-supplied; machine repaired"
                  value={reopenReason}
                  onChange={(e) => setReopenReason(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 p-2.5 text-xs text-white placeholder-zinc-500 focus:border-zinc-500 focus:outline-none"
                />
              </div>

              <div className="mt-5 flex justify-end gap-3">
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => setActiveModal(null)}
                  className="rounded-lg border border-zinc-700 px-4 py-2 text-xs text-zinc-300 hover:bg-zinc-800 disabled:opacity-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="rounded-lg bg-blue-600 px-5 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
                >
                  {submitting ? "Reopening..." : "Confirm & Unfreeze"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
