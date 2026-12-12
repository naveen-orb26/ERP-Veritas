import Link from "next/link"
import StatusBadge from "@/components/common/status-badge"

type Props = {
  batch: any
}


export default function BatchHeader({
  batch,
}: Props) {

  return (

    <div
      className="
        mb-8
        rounded-xl
        border
        border-zinc-800
        bg-zinc-900
        p-6
      "
    >

      <Link
        href={`/production/job-cards/${batch.production}`}
        className="
          mb-6
          inline-flex
          text-sm
          text-blue-400
          hover:text-blue-300
        "
      >
        ← Back to Job Card
      </Link>

      <div
        className="
          grid
          gap-6
          lg:grid-cols-2
        "
      >

        <div>

          <h1
            className="
              text-3xl
              font-bold
            "
          >
            {batch.batch_number}
          </h1>

          <p
            className="
              mt-2
              text-zinc-400
            "
          >
            Job Card :
            {" "}
            {batch.job_card_number}
          </p>

        </div>

        <div
          className="
            flex
            flex-wrap
            items-center
            gap-2
            justify-start
            lg:justify-end
          "
        >
          <StatusBadge status={batch.status} />

          {batch.is_frozen && (
            <span
              className="
                inline-flex
                items-center
                gap-1.5
                rounded-md
                border
                border-cyan-500/40
                bg-cyan-950/50
                px-3
                py-1.5
                text-sm
                font-semibold
                text-cyan-300
                shadow-sm
              "
            >
              <span className="h-2 w-2 rounded-full bg-cyan-400 animate-pulse" />
              ❄ FROZEN
            </span>
          )}
        </div>

      </div>

      <div
        className="
          mt-8
          grid
          gap-6
          md:grid-cols-2
          xl:grid-cols-4
        "
      >

        <div>

          <p
            className="
              text-sm
              text-zinc-500
            "
          >
            Sales Order
          </p>

          <p
            className="
              mt-1
              font-medium
            "
          >
            {batch.sales_order_id ? (
              <Link
                href={`/sales/${batch.sales_order_id}`}
                className="text-blue-400 hover:text-blue-300 underline"
              >
                {batch.sales_order_number ?? `SO #${batch.sales_order_id}`}
              </Link>
            ) : (
              batch.sales_order_number ?? "-"
            )}
          </p>

        </div>

        <div>

          <p
            className="
              text-sm
              text-zinc-500
            "
          >
            Customer
          </p>

          <p
            className="
              mt-1
              font-medium
            "
          >
            {batch.customer_name ?? "-"}
          </p>

        </div>

        <div>

          <p
            className="
              text-sm
              text-zinc-500
            "
          >
            Current Stage
          </p>

          <p
            className="
              mt-1
              font-medium
            "
          >
            {
            typeof batch.current_stage === "string"
                ? batch.current_stage
                : batch.current_stage?.stage_name ?? "-"
            }
          </p>

        </div>

        <div>

          <p
            className="
              text-sm
              text-zinc-500
            "
          >
            Production Request
          </p>

          <p
            className="
              mt-1
              font-medium
            "
          >
            PR-{batch.production_request_id}
          </p>

        </div>

      </div>

      {/* FROZEN BATCH ADVISORY BANNER */}
      {batch.is_frozen && (
        <div className="mt-8 rounded-xl border border-cyan-800/60 bg-gradient-to-r from-cyan-950/50 via-zinc-900 to-zinc-900 p-5 shadow-lg">
          <div className="flex items-start gap-3">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-cyan-700/50 bg-cyan-900/40 text-cyan-300 text-lg">
              ❄
            </span>
            <div className="space-y-2 flex-1">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-base font-bold text-cyan-200">
                  Production Batch Frozen
                </h3>
                {batch.frozen_at && (
                  <span className="text-xs text-zinc-400">
                    Frozen on: {new Date(batch.frozen_at).toLocaleString()}
                  </span>
                )}
              </div>

              <p className="text-xs text-zinc-300 leading-relaxed">
                Production for this batch was closed by management. Stage progression is suspended, while existing production history and completed stages remain preserved.
              </p>

              <div className="rounded-lg border border-zinc-800 bg-zinc-950/80 p-3 text-xs space-y-1.5">
                <p className="text-zinc-400">
                  <span className="text-zinc-500 font-medium">Freeze Reason:</span>{" "}
                  <strong className="text-zinc-200 font-semibold">
                    {batch.frozen_reason || "Production was explicitly closed."}
                  </strong>
                </p>
                {batch.frozen_by && (
                  <p className="text-zinc-400">
                    <span className="text-zinc-500 font-medium">Closed By:</span>{" "}
                    <span className="text-zinc-300">User #{batch.frozen_by}</span>
                  </p>
                )}
              </div>

              <div className="pt-1 flex flex-wrap items-center justify-between gap-3 text-xs">
                <p className="text-zinc-400">
                  Reopening must be managed through the parent Sales Order Line.
                </p>
                <div className="flex items-center gap-3">
                  {batch.sales_order_id && (
                    <Link
                      href={`/sales/${batch.sales_order_id}`}
                      className="inline-flex items-center gap-1 font-semibold text-cyan-400 hover:text-cyan-300 underline underline-offset-2"
                    >
                      Go to Sales Order #{batch.sales_order_number || batch.sales_order_id} →
                    </Link>
                  )}
                  <Link
                    href={`/production/job-cards/${batch.production}`}
                    className="inline-flex items-center gap-1 text-zinc-400 hover:text-zinc-200 underline underline-offset-2"
                  >
                    View Parent Job Card →
                  </Link>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

    </div>

  )

}