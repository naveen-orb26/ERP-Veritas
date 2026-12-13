import type { InspectionHeader } from "@/lib/api/inspection-types"
import type { ReactNode } from "react"
import StatusBadge from "@/components/common/status-badge"

type Props = {
  header: InspectionHeader
}

function Row({
  label,
  value,
}: {
  label: string
  value: ReactNode
}) {
  return (
    <div
      className="
        flex
        items-center
        justify-between
        border-b
        border-zinc-800
        py-3
      "
    >
      <span
        className="
          text-sm
          text-zinc-400
        "
      >
        {label}
      </span>

      <span
        className="
          font-medium
        "
      >
        {value ?? "-"}
      </span>
    </div>
  )
}

export default function InspectionHeader({
  header,
}: Props) {

  return (

    <div
      className="
        rounded-xl
        border
        border-zinc-800
        bg-zinc-900
        p-6
      "
    >

      <div
        className="
          flex
          items-start
          justify-between
        "
      >

        <div>

          <h1
            className="
              text-3xl
              font-bold
            "
          >
            Inspection
          </h1>

          <p
            className="
              mt-2
              text-zinc-400
            "
          >
            Inspection #{header.inspection_id}
          </p>

        </div>

        <StatusBadge
          status={header.status}
        />

      </div>

      <div
        className="
          mt-8
          grid
          gap-4
          md:grid-cols-2
        "
      >

        <Row
          label="Batch"
          value={header.batch_number}
        />

        <Row
          label="Job Card"
          value={header.job_card_number}
        />

        <Row
          label="Production Request"
          value={header.production_request_number}
        />

        <Row
          label="Sales Order"
          value={header.sales_order_number}
        />

        <Row
          label="Customer"
          value={header.customer_name}
        />

        <Row
          label="Inspection Date"
          value={header.inspection_date}
        />

      </div>

    </div>

  )

}