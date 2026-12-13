"use client"
import type { InspectionPrefill } from "@/lib/api/inspection-types"
import type { ReactNode } from "react"

import { errorMessage } from "@/lib/error-message"

import {
  useEffect,
  useState,
} from "react"

import {
  useRouter,
} from "next/navigation"

import {
  createInspection,
} from "@/lib/api/inspections-client"

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL

export default function
InspectionForm({
  batchId,
}: {
  batchId: number
}) {

  const router =
    useRouter()

  const [
    prefill,
    setPrefill,
  ] = useState<InspectionPrefill | null>(null)

  const [
    accepted,
    setAccepted,
  ] = useState(0)

  const [
    rejected,
    setRejected,
  ] = useState(0)

  const [
    remarks,
    setRemarks,
  ] = useState("")

  const [
    error,
    setError,
  ] = useState("")

  const [
    loading,
    setLoading,
  ] = useState(false)

  const [
    prefillError,
    setPrefillError,
  ] = useState("")

  useEffect(() => {

    async function loadPrefill() {

      try {
        const response =
          await fetch(
            `${API_BASE_URL}/api/inspection/prefill/?batch=${batchId}`,
            {
              credentials: "include",
            }
          )

        const contentType = response.headers.get("content-type")
        let data: InspectionPrefill & { detail?: string; non_field_errors?: string[] }
        if (contentType && contentType.includes("application/json")) {
          data = await response.json()
        } else {
          const text = await response.text()
          throw new Error(text.slice(0, 150) || "Failed to load prefill details from server.")
        }

        if (!response.ok) {
          throw new Error(data.detail || data.non_field_errors?.[0] || "Failed to load batch inspection prefill.")
        }

        setPrefill(data)
      } catch (err) {
        setPrefillError(errorMessage(err) || "Failed to load batch details for inspection.")
      }
    }

    if (batchId) {
      loadPrefill()
    }

  }, [batchId])

  async function
  handleSubmit(
    e: React.FormEvent
  ) {

    e.preventDefault()

    if (loading) return

    const remainingQty =
      prefill?.inspection?.remaining_quantity
      ?? prefill?.remaining_for_inspection
      ?? prefill?.production?.planned_quantity
      ?? 0

    if (accepted + rejected !== remainingQty) {
      setError(
        `Accepted (${accepted}) + Rejected (${rejected}) must equal required quantity (${remainingQty}).`
      )
      return
    }

    setError("")

    setLoading(true)

    try {

      const inspection = await createInspection({

        batch: batchId,

        accepted_quantity: accepted,

        rejected_quantity: rejected,

        remarks,

      })

      router.replace(
        `/inspection/${inspection.id}`
      )

    } catch (error) {

      try {

        const parsed =
          JSON.parse(
            errorMessage(error)
          )

        setError(

          parsed.non_field_errors?.[0]

          ||

          parsed.detail

          ||

          "Failed to create inspection."
        )

      } catch {

        setError(
          errorMessage(error)
        )
      }

    } finally {

      setLoading(false)
    }
  }

  if (prefillError) {
    return (
      <div className="p-8 text-white max-w-3xl mx-auto">
        <h1 className="mb-4 text-3xl font-bold">
          Inspection Unavailable
        </h1>
        <div className="rounded-xl border border-red-800 bg-red-900/20 p-6 text-red-300">
          <p className="font-medium">{prefillError}</p>
          <div className="mt-6 flex gap-4">
            <button
              onClick={() => router.push(`/production/batches/${batchId}`)}
              className="rounded-lg bg-zinc-800 px-4 py-2 text-sm font-medium hover:bg-zinc-700"
            >
              Back to Batch
            </button>
            <button
              onClick={() => router.push("/inspection")}
              className="rounded-lg bg-zinc-800 px-4 py-2 text-sm font-medium hover:bg-zinc-700"
            >
              Inspection List
            </button>
          </div>
        </div>
      </div>
    )
  }

  if (!prefill) {

    return (
      <div className="p-8 text-white">
        Loading inspection details...
      </div>
    )
  }

  const remainingInspection =
    prefill.inspection?.remaining_quantity
    ?? prefill.remaining_for_inspection
    ?? 0

  if (remainingInspection <= 0) {

    return (

        <div className="p-8 text-white max-w-3xl mx-auto">

        <h1
            className="
            mb-4
            text-3xl
            font-bold
            "
        >
            Inspection Complete
        </h1>

        <div
            className="
            rounded-xl
            border
            border-green-800
            bg-green-900/20
            p-6
            "
        >

            <p className="text-green-300">
              This batch has already been fully inspected.
            </p>

            <div className="mt-6 flex gap-4">
              <button
                onClick={() => router.push(`/production/batches/${batchId}`)}
                className="rounded-lg bg-zinc-800 px-4 py-2 text-sm font-medium hover:bg-zinc-700"
              >
                Back to Batch
              </button>
              <button
                onClick={() => router.push("/inspection")}
                className="rounded-lg bg-zinc-800 px-4 py-2 text-sm font-medium hover:bg-zinc-700"
              >
                Inspection List
              </button>
            </div>

        </div>

        </div>
    )
  }

  return (

    <div
      className="
        p-8
        text-white
      "
    >

      <h1
        className="
          mb-6
          text-3xl
          font-bold
        "
      >
        Record Inspection
      </h1>

      <div
        className="
          mb-8
          grid
          gap-4
          md:grid-cols-3
        "
      >

        <Metric
          label="Batch Number"
          value={prefill.batch.batch_number}
        />

        <Metric
          label="Job Card"
          value={prefill.job_card.job_card_number}
        />

        <Metric
          label="Product"
          value={prefill.product.product_name}
        />

        <Metric
          label="Customer"
          value={prefill.customer.name}
        />

        <Metric
          label="Sales Order"
          value={prefill.sales_order.order_number}
        />

        <Metric
          label="SR Number"
          value={prefill.product.sr_number}
        />

        <Metric
          label="Variant"
          value={prefill.product.variant}
        />

        <Metric
          label="Color"
          value={prefill.product.color}
        />

        <Metric
          label="Planned Quantity"
          value={prefill.production.planned_quantity}
        />

        <Metric
          label="Remaining For Inspection"
          value={prefill.inspection.remaining_quantity}
        />

      </div>

      {
        error && (

          <div
            className="
              mb-4
              rounded-lg
              border
              border-red-800
              bg-red-900/20
              p-4
              text-red-400
            "
          >
            {error}
          </div>
        )
      }

      <form
        onSubmit={
          handleSubmit
        }

        className="
          space-y-4
        "
      >
        <div>

        <label
            className="
            mb-2
            block
            text-sm
            text-zinc-400
            "
        >
            Accepted Quantity
        </label>

        <input

          type="number"

          value={accepted}

          onChange={(e) =>
            setAccepted(
              Number(
                e.target.value
              )
            )
          }

          placeholder="Accepted Quantity"

          className="
            w-full
            rounded-lg
            border
            border-zinc-700
            bg-zinc-900
            p-3
          "
        />
        
        </div>
            <div>

            <label
                className="
                mb-2
                block
                text-sm
                text-zinc-400
                "
            >
                Rejected Quantity
        </label>
    
        <input

          type="number"

          value={rejected}

          onChange={(e) =>
            setRejected(
              Number(
                e.target.value
              )
            )
          }

          placeholder="Rejected Quantity"

          className="
            w-full
            rounded-lg
            border
            border-zinc-700
            bg-zinc-900
            p-3
          "
        />
        </div>
        <div>

            <label
                className="
                mb-2
                block
                text-sm
                text-zinc-400
                "
            >
                Remarks
            </label>

            <textarea

          value={remarks}

          onChange={(e) =>
            setRemarks(
              e.target.value
            )
          }

          placeholder="Remarks"

          className="
            w-full
            rounded-lg
            border
            border-zinc-700
            bg-zinc-900
            p-3
          "
        />
        </div>
        <button

          type="submit"

          disabled={loading}

          className="
            rounded-lg
            bg-green-600
            px-4
            py-2
          "
        >

          {
            loading
            ? "Recording..."
            : "Record Inspection"
          }

        </button>

      </form>

    </div>
  )
}

function Metric({
  label,
  value,
}: {
  label: string
  value: ReactNode
}) {

  return (

    <div
      className="
        rounded-xl
        border
        border-zinc-800
        p-4
      "
    >

      <p
        className="
          text-xs
          text-zinc-500
        "
      >
        {label}
      </p>

      <p
        className="
          mt-2
          font-semibold
        "
      >
        {value}
      </p>

    </div>
  )
}