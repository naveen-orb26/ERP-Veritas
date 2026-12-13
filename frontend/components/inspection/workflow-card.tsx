import type { InspectionWorkflow } from "@/lib/api/inspection-types"
import Link from "next/link"

type Props = {

  workflow: InspectionWorkflow

}

export default function WorkflowCard({

  workflow,

}: Props) {

  const canPack = workflow.remaining_to_pack > 0
  const batchId = workflow.batch_id

  return (

    <div
      className="
        rounded-xl
        border
        border-zinc-800
        bg-zinc-900
        p-6
        flex
        flex-col
        justify-between
      "
    >

      <div>

        <h2
          className="
            text-xl
            font-semibold
          "
        >
          Workflow
        </h2>

        <div
          className="
            mt-6
            space-y-5
          "
        >

          <div>

            <p
              className="
                text-xs
                uppercase
                tracking-wide
                text-zinc-500
              "
            >
              Current Status
            </p>

            <p
              className="
                mt-2
                text-lg
                font-semibold
              "
            >
              {workflow.status_display}
            </p>

          </div>

          <div>

            <p
              className="
                text-xs
                uppercase
                tracking-wide
                text-zinc-500
              "
            >
              Next Stage
            </p>

            <p
              className="
                mt-2
                text-lg
                font-semibold
                text-zinc-200
              "
            >
              {canPack ? "Packing" : "Packing Complete / Finished Stock"}
            </p>

          </div>

          <div>

            <p
              className="
                text-xs
                uppercase
                tracking-wide
                text-zinc-500
              "
            >
              Remaining To Pack
            </p>

            <p
              className={`
                mt-2
                text-lg
                font-semibold
                ${canPack ? "text-yellow-400" : "text-green-400"}
              `}
            >
              {workflow.remaining_to_pack} units
            </p>

          </div>

        </div>

      </div>

      <div className="mt-8 border-t border-zinc-800/80 pt-6">

        {canPack && batchId ? (

          <Link
            href={`/packing/packets/create?batch=${batchId}`}
            className="
              inline-flex
              w-full
              items-center
              justify-center
              rounded-xl
              bg-lime-400
              px-5
              py-3
              font-semibold
              text-black
              transition-all
              hover:bg-lime-300
              hover:shadow-lg
              hover:shadow-lime-400/20
            "
          >
            Proceed to Packing (Generate Packets) →
          </Link>

        ) : (

          <Link
            href="/packing/packets"
            className="
              inline-flex
              w-full
              items-center
              justify-center
              rounded-xl
              border
              border-zinc-700
              bg-zinc-800
              px-5
              py-3
              font-medium
              text-white
              transition-all
              hover:bg-zinc-700
            "
          >
            View Generated Packets →
          </Link>

        )}

      </div>

    </div>

  )

}