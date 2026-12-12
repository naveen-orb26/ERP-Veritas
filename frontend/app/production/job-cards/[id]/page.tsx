import JobCardDetail from "@/components/production/tracking/job-card/job-card-detail"

import {
  getJobCard,
} from "@/lib/api/production-server"

interface Props {

  params: Promise<{
    id: string
  }>

}

export default async function JobCardPage({
  params,
}: Props) {
  try {
    const { id } = await params
    console.log("[JobCardPage] Fetching id:", id)
    const jobCard = await getJobCard(id)
    console.log("[JobCardPage] jobCard received:", jobCard?.header?.job_card_number)
    return <JobCardDetail jobCard={jobCard}/>
  } catch (err: any) {
    console.error("[JobCardPage] Error caught:", err)
    return (
      <div className="p-8 text-white">
        <h1 className="text-xl font-bold text-red-400">Failed to load Job Card</h1>
        <p className="mt-2 text-zinc-300">{err?.message || String(err)}</p>
      </div>
    )
  }
}