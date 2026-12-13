import type { InspectionDetailData } from "@/lib/api/inspection-types"
import InspectionHeader from "./inspection-header"

import OrderProductCard from "../production/tracking/batch/order-product-card"

import InspectionResultsCard from "./inspection-results-card"

import PacketSummaryCard from "./packet-summary-card"

import WorkflowCard from "./workflow-card"

import FooterCard from "../production/tracking/job-card/footer-card"

type Props = {

  inspection: InspectionDetailData

}

export default function InspectionDetail({

  inspection,

}: Props) {

  return (

    <div
      className="
        mx-auto
        max-w-7xl
        p-8
        text-white
      "
    >

      <InspectionHeader

        header={inspection.header}

      />

      <div
        className="
          mt-8
          grid
          gap-6
          xl:grid-cols-2
        "
      >

        <OrderProductCard

          data={inspection}

        />

        <InspectionResultsCard
          inspection={{
            ...inspection.inspection_summary,
            // The detail response has no top-level id.
            id: inspection.header.inspection_id,
          }}
        />

      </div>

      <div
        className="
          mt-6
          grid
          gap-6
          xl:grid-cols-2
        "
      >

        <PacketSummaryCard

          packet={inspection.packet_summary}

        />

        <WorkflowCard

          workflow={inspection.workflow}

        />

      </div>

      <FooterCard

        footer={inspection.footer}

      />

    </div>

  )

}