function Metric({
  label,
  value,
  color = "text-white",
}: {
  label: string
  value: any
  color?: string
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
        className={`font-semibold ${color}`}
      >
        {value}
      </span>

    </div>

  )
}

type Props = {

  inspection: any

}

export default function InspectionResultsCard({

  inspection,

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

      <h2
        className="
          mb-6
          text-xl
          font-semibold
        "
      >
        Inspection Results
      </h2>

      <Metric
        label="Batch Quantity"
        value={inspection.batch_quantity}
      />

      <Metric
        label="Accepted Quantity"
        value={inspection.accepted_quantity}
        color="text-green-400"
      />

      <Metric
        label="Rejected Quantity"
        value={inspection.rejected_quantity}
        color="text-red-400"
      />

      <Metric
        label="Total Inspected"
        value={inspection.total_inspected}
      />

      <Metric
        label="Completion"
        value={`${inspection.completion_percentage}%`}
        color="text-blue-400"
      />

      <Metric
        label="Inspector"
        value={inspection.inspected_by}
      />

      <div
        className="
          mt-6
        "
      >

        <p
          className="
            mb-2
            text-sm
            text-zinc-400
          "
        >
          Remarks
        </p>

        <div
          className="
            min-h-24
            rounded-lg
            border
            border-zinc-800
            bg-zinc-950/40
            p-4
            text-sm
          "
        >

          {inspection.remarks || "-"}

        </div>

      </div>

    </div>

  )

}