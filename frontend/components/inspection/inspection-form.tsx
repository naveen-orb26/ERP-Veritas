"use client"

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
  ] = useState<any>(null)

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

  useEffect(() => {

    async function loadPrefill() {

      const response =
        await fetch(
          `${API_BASE_URL}/api/inspection/prefill/?batch=${batchId}`,
          {
            credentials: "include",
          }
        )

      
      console.log("Status:", response.status)
      const data = await response.json()
      
      console.log("Status:", response.status)
      console.log("Prefill:", data)

      setPrefill(data)  
    }

    loadPrefill()

  }, [batchId])

  async function
  handleSubmit(
    e: React.FormEvent
  ) {

    e.preventDefault()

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

   } catch (error: any) {

  try {

    const parsed =
      JSON.parse(
        error.message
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
      error.message
    )
  }

} finally {

      setLoading(false)
    }
  }

  if (!prefill) {

    console.log("Prefill is still null")

    return (
      <div className="p-8 text-white">
        Loading...
      </div>
    )
  }

  if (
    prefill.remaining_for_inspection <= 0
    ) {

    return (

        <div className="p-8 text-white">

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

            This batch has already
            been fully inspected.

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
  value: any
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