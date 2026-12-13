import type { PacketSerializer, InspectionListSerializer } from "@/lib/api/generated-types"
import { unstable_rethrow } from "next/navigation"
import Link from "next/link"
import { getPackets } from "@/lib/api/packets-server"
import { getInspections } from "@/lib/api/inspection-server"
import StatusBadge from "@/components/common/status-badge"
import { Package, Boxes, CheckCircle2, ArrowRight } from "lucide-react"

export const dynamic = "force-dynamic"

export default async function PackingHubPage() {
  let packets: PacketSerializer[] = []
  let inspections: InspectionListSerializer[] = []

  try {
    packets = await getPackets()
  } catch (e) {
    unstable_rethrow(e)
    console.error("Failed to load packets:", e)
  }

  try {
    inspections = await getInspections()
  } catch (e) {
    unstable_rethrow(e)
    console.error("Failed to load inspections:", e)
  }

  // Calculate high-level packing KPIs
  const totalPackets = packets.length
  const totalUnitsPacked = packets.reduce(
    (sum: number, p) => sum + (Number(p.units_in_packet) || 0),
    0
  )
  const batchesAwaitingPacking = inspections.filter(
    (ins) => (ins.accepted_quantity || 0) > 0
  )

  return (
    <div className="mx-auto max-w-7xl p-8 text-white">
      {/* Top Header */}
      <div className="mb-8 flex flex-col justify-between gap-4 md:flex-row md:items-center">
        <div>
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-lime-400 text-black">
              <Boxes className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-3xl font-bold tracking-tight">Packing Module</h1>
              <p className="mt-1 text-sm text-zinc-400">
                Generate standard packaging units, track packet inventory, and prepare orders for dispatch.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <Link
            href="/packing/packets"
            className="inline-flex items-center gap-2 rounded-xl border border-zinc-700 bg-zinc-800/80 px-4 py-2.5 text-sm font-medium text-zinc-200 transition-colors hover:bg-zinc-700"
          >
            <Package className="h-4 w-4" />
            View All Packets ({totalPackets})
          </Link>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="mb-10 grid gap-5 sm:grid-cols-3">
        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/80 p-5 backdrop-blur-md">
          <p className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
            Total Packets Generated
          </p>
          <p className="mt-2 text-3xl font-bold text-white">{totalPackets}</p>
          <p className="mt-1 text-xs text-zinc-400">Active barcode/labeled packets</p>
        </div>

        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/80 p-5 backdrop-blur-md">
          <p className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
            Total Units Packed
          </p>
          <p className="mt-2 text-3xl font-bold text-lime-400">
            {totalUnitsPacked.toLocaleString()}
          </p>
          <p className="mt-1 text-xs text-zinc-400">Units secured in finished stock</p>
        </div>

        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/80 p-5 backdrop-blur-md">
          <p className="text-xs font-semibold uppercase tracking-wider text-zinc-500">
            Inspected Batches
          </p>
          <p className="mt-2 text-3xl font-bold text-cyan-400">
            {batchesAwaitingPacking.length}
          </p>
          <p className="mt-1 text-xs text-zinc-400">Batches passed QC with accepted stock</p>
        </div>
      </div>

      {/* Section 1: Batches Ready for Packet Generation */}
      <div className="mb-12">
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-xl font-semibold">Batches Ready for Packaging</h2>
            <p className="text-sm text-zinc-400">
              Select an inspected batch to generate standard packets based on product pack sizes.
            </p>
          </div>
          <Link
            href="/inspection"
            className="text-xs font-medium text-zinc-400 hover:text-white"
          >
            View Inspection Records →
          </Link>
        </div>

        <div className="overflow-hidden rounded-2xl border border-zinc-800 bg-zinc-900/60">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-zinc-800 bg-zinc-900 text-xs uppercase text-zinc-400">
              <tr>
                <th className="px-5 py-3.5">Batch</th>
                <th className="px-5 py-3.5">Customer</th>
                <th className="px-5 py-3.5">Job Card</th>
                <th className="px-5 py-3.5">Accepted Qty</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/60">
              {batchesAwaitingPacking.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-5 py-8 text-center text-zinc-500">
                    No inspected batches found ready for packing.
                  </td>
                </tr>
              ) : (
                batchesAwaitingPacking.map((ins) => (
                  <tr key={ins.id} className="hover:bg-zinc-800/30 transition-colors">
                    <td className="px-5 py-4 font-medium text-white">
                      <Link
                        href={`/production/batches/${ins.batch_id}`}
                        className="text-lime-400 hover:underline"
                      >
                        {ins.batch_number}
                      </Link>
                    </td>
                    <td className="px-5 py-4 text-zinc-300">
                      {ins.customer_name ?? "—"}
                    </td>
                    <td className="px-5 py-4 text-zinc-300">
                      {ins.job_card_number}
                    </td>
                    <td className="px-5 py-4 font-semibold text-green-400">
                      {ins.accepted_quantity} units
                    </td>
                    <td className="px-5 py-4">
                      <StatusBadge status={ins.status} />
                    </td>
                    <td className="px-5 py-4 text-right">
                      <div className="inline-flex items-center gap-2">
                        <Link
                          href={`/packing/packets/create?batch=${ins.batch_id}`}
                          className="inline-flex items-center gap-1.5 rounded-lg bg-lime-400 px-3.5 py-1.5 text-xs font-semibold text-black transition-colors hover:bg-lime-300"
                        >
                          Generate Packets
                          <ArrowRight className="h-3 w-3" />
                        </Link>
                        <Link
                          href={`/inspection/${ins.id}`}
                          className="inline-flex items-center rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-xs font-medium text-zinc-300 hover:bg-zinc-700"
                        >
                          QC Details
                        </Link>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Section 2: Recent Packets */}
      <div>
        <div className="mb-4 flex items-center justify-between">
          <div>
            <h2 className="text-xl font-semibold">Recent Packets</h2>
            <p className="text-sm text-zinc-400">
              Individual barcode-tagged packets created and assigned to finished inventory.
            </p>
          </div>
          <Link
            href="/packing/packets"
            className="text-xs font-medium text-lime-400 hover:underline"
          >
            View All ({packets.length}) →
          </Link>
        </div>

        <div className="overflow-hidden rounded-2xl border border-zinc-800 bg-zinc-900/60">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-zinc-800 bg-zinc-900 text-xs uppercase text-zinc-400">
              <tr>
                <th className="px-5 py-3.5">Packet #</th>
                <th className="px-5 py-3.5">Customer</th>
                <th className="px-5 py-3.5">Order</th>
                <th className="px-5 py-3.5">Product</th>
                <th className="px-5 py-3.5">Units</th>
                <th className="px-5 py-3.5">Status</th>
                <th className="px-5 py-3.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/60">
              {packets.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-5 py-8 text-center text-zinc-500">
                    No packets have been generated yet. Use the table above to generate packets from inspected batches.
                  </td>
                </tr>
              ) : (
                packets.slice(0, 10).map((packet) => (
                  <tr key={packet.id} className="hover:bg-zinc-800/30 transition-colors">
                    <td className="px-5 py-4 font-mono font-medium text-blue-400">
                      <Link
                        href={`/packing/packets/${packet.id}`}
                        className="hover:underline"
                      >
                        {packet.packet_number}
                      </Link>
                    </td>
                    <td className="px-5 py-4 text-zinc-300">
                      {packet.customer_name ?? "—"}
                    </td>
                    <td className="px-5 py-4 text-zinc-300">
                      {packet.sales_order_number ?? "—"}
                    </td>
                    <td className="px-5 py-4 text-zinc-300">
                      {packet.product_name ?? "—"}
                    </td>
                    <td className="px-5 py-4 font-semibold text-white">
                      {packet.units_in_packet}
                    </td>
                    <td className="px-5 py-4">
                      <span className="inline-flex rounded-full bg-zinc-800 px-2.5 py-0.5 text-xs font-medium text-zinc-300">
                        {packet.status}
                      </span>
                    </td>
                    <td className="px-5 py-4 text-right">
                      <Link
                        href={`/packing/packets/${packet.id}`}
                        className="inline-flex items-center rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1 text-xs font-medium text-zinc-200 hover:bg-zinc-700"
                      >
                        Details
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
