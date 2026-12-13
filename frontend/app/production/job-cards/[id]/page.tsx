import { unstable_rethrow } from "next/navigation"

import JobCardDetail from "@/components/production/tracking/job-card/job-card-detail"
import { getJobCard } from "@/lib/api/production-server"

interface Props {
  params: Promise<{
    id: string
  }>
}

export default async function JobCardPage({ params }: Props) {
  const { id } = await params
  let jobCard: Awaited<ReturnType<typeof getJobCard>> | null = null
  let error = ""
  try {
    jobCard = await getJobCard(id)
  } catch (err) {
    // Let Next.js handle its own redirects (e.g. expired session -> /login).
    unstable_rethrow(err)
    error = err instanceof Error ? err.message : String(err)
  }

  if (!jobCard) {
    return (
      <div className="p-8 text-white">
        <h1 className="text-xl font-bold text-red-400">Failed to load Job Card</h1>
        <p className="mt-2 text-zinc-300">{error || "Job card not found."}</p>
      </div>
    )
  }
  return <JobCardDetail jobCard={jobCard} jobCardId={id} />
}
