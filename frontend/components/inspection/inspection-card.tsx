"use client"
import type { BatchDetail } from "@/lib/api/production-types"

import Link from "next/link"

type Props = {
  batch: BatchDetail
}

export default function InspectionCard({
  batch,
}: Props) {

  const inspection =
    batch.inspection

  return (

    <div
      className="
        mt-6
        rounded-xl
        border
        border-zinc-800
        bg-zinc-900/40
        p-6
      "
    >

      <h2
        className="
          text-xl
          font-semibold
        "
      >
        Inspection
      </h2>

      {!inspection.exists || !inspection.detail ? (

        <>

          <p
            className="
              mt-2
              text-sm
              text-zinc-400
            "
          >
            Inspection has not been recorded yet.
          </p>

          {inspection.can_create && (

            <Link

              href={`/inspection/create?batch=${batch.id}`}

              className="
                mt-5
                inline-flex
                rounded-lg
                bg-blue-600
                px-4
                py-2
                text-sm
                font-medium
              "

            >
              Start Inspection
            </Link>

          )}

        </>

      ) : (

        <>

          <p
            className="
              mt-2
              text-sm
              text-green-400
            "
          >
            Inspection completed.
          </p>

          <Link

            href={`/inspection/${inspection.detail.id}`}

            className="
              mt-5
              inline-flex
              rounded-lg
              bg-green-600
              px-4
              py-2
              text-sm
              font-medium
            "

          >
            View Inspection
          </Link>

        </>

      )}

    </div>

  )

}