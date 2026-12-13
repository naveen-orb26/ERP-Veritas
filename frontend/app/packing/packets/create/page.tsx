import Link from "next/link"
import { unstable_rethrow } from "next/navigation"
import {
  getInspectionByBatch,
} from "@/lib/api/inspections-server"

import PacketGenerationForm
from "@/components/production/packet-generation-form"

export default async function
PacketCreatePage({
  searchParams,
}: {
  searchParams: Promise<{
    batch?: string
  }>
}) {

  const params = await searchParams

  if (!params.batch) {
    return (
      <div className="mx-auto max-w-2xl p-8 text-center text-white">
        <h1 className="mb-4 text-3xl font-bold">Generate Packets</h1>
        <p className="mb-6 text-zinc-400">
          A completed and inspected production batch is required to generate packets.
        </p>
        <Link
          href="/inspection"
          className="inline-flex items-center rounded-lg bg-lime-400 px-5 py-2.5 font-semibold text-black transition-colors hover:bg-lime-300"
        >
          View Inspected Batches →
        </Link>
      </div>
    )
  }

  let inspection
  try {
    inspection = await getInspectionByBatch(params.batch)
  } catch (err) {
    unstable_rethrow(err)
    return (
      <div className="mx-auto max-w-2xl p-8 text-center text-white">
        <h1 className="mb-4 text-3xl font-bold text-red-400">Inspection Record Not Found</h1>
        <p className="mb-6 text-zinc-400">
          No completed inspection was found for Batch #{params.batch}. Ensure inspection is completed first.
        </p>
        <Link
          href="/inspection"
          className="inline-flex items-center rounded-lg bg-zinc-800 px-5 py-2.5 font-medium text-white hover:bg-zinc-700"
        >
          Back to Inspections
        </Link>
      </div>
    )
  }

  return (
    <PacketGenerationForm
      inspection={inspection}
    />
  )
}