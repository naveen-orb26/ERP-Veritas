import type { ComponentProps } from "react"

import JobHeader from "./job-header"

import OrderProductCard from "../batch/order-product-card"

import PlanningSummaryCard from "./planning-summary-card"

import QuantitySummaryCard from "./quantity-summary-card"

import BatchSummaryCard from "./batch-summary-card"

import ProgressSummaryCard from "./progress-summary-card"

import WorkflowCard from "./workflow-card"

import FooterCard from "./footer-card"

import MaterialsCard from "./materials-card"

/** GET /api/production/{id}/ (ProductionDetailSerializer): each section is
 * typed by the card that renders it. */
type JobCardDetailData = ComponentProps<typeof OrderProductCard>["data"] & {
  header: ComponentProps<typeof JobHeader>["header"]
  planning_summary: ComponentProps<typeof PlanningSummaryCard>["planning"]
  quantity_summary: ComponentProps<typeof QuantitySummaryCard>["quantity"]
  progress_summary: ComponentProps<typeof ProgressSummaryCard>["progress"]
  batch_summary: ComponentProps<typeof BatchSummaryCard>["batches"]
  workflow: ComponentProps<typeof WorkflowCard>["workflow"]
  footer: ComponentProps<typeof FooterCard>["footer"]
}

type Props = {

  jobCard: JobCardDetailData

  jobCardId: number | string

}

export default function JobCardDetail({

  jobCard,

  jobCardId,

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

      <JobHeader

        header={jobCard.header}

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

          data={jobCard}

        />

        <PlanningSummaryCard

          planning={jobCard.planning_summary}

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

        <QuantitySummaryCard

          quantity={jobCard.quantity_summary}

        />

        <ProgressSummaryCard

          progress={jobCard.progress_summary}

        />

      </div>

      <BatchSummaryCard

        batches={jobCard.batch_summary}

      />

      <MaterialsCard jobCardId={jobCardId} />

      <WorkflowCard

        workflow={jobCard.workflow}

      />

      <FooterCard

        footer={jobCard.footer}

      />

    </div>

  )

}