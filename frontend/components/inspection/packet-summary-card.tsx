import type { InspectionPacketSummary } from "@/lib/api/inspection-types"
import type { ReactNode } from "react"
function Row({
  label,
  value,
  color = "text-white",
}: {
  label: string
  value: ReactNode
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

  packet: InspectionPacketSummary

}

export default function PacketSummaryCard({

  packet,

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
        Packing Summary
      </h2>

      <Row
        label="Total Packets"
        value={packet.total_packets}
      />

      <Row
        label="Packed Quantity"
        value={packet.packed_quantity}
        color="text-blue-400"
      />

      <Row
        label="Remaining To Pack"
        value={packet.remaining_to_pack}
        color="text-yellow-400"
      />

    </div>

  )

}