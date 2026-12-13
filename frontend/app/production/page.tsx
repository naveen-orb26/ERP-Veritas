import type { ProductionListSerializer, ProductionRequestSerializer } from "@/lib/api/generated-types"
import { unstable_rethrow } from "next/navigation"
import Link from "next/link"
import StatusBadge from "@/components/common/status-badge"
import { getJobCards } from "@/lib/api/job-cards-server"
import { getProductionRequests } from "@/lib/api/production-server"
import {
  Factory,
  ClipboardList,
  Layers,
  CheckCircle2,
  Clock,
  ArrowRight,
  Plus,
  Play,
  FileText,
} from "lucide-react"

export const dynamic = "force-dynamic"

export default async function ProductionHubPage() {
  let jobCards: ProductionListSerializer[] = []
  let requests: ProductionRequestSerializer[] = []

  try {
    jobCards = await getJobCards()
  } catch (e) {
    unstable_rethrow(e)
    console.error("Failed to load job cards:", e)
  }

  try {
    requests = await getProductionRequests()
  } catch (e) {
    unstable_rethrow(e)
    console.error("Failed to load production requests:", e)
  }

  const totalJobCards = jobCards.length
  const inProgressCards = jobCards.filter(
    (j) =>
      j.status === "IN_PROGRESS" ||
      j.status === "WIP" ||
      j.status === "IN_PRODUCTION"
  ).length
  const completedCards = jobCards.filter(
    (j) => j.status === "COMPLETED" || j.status === "FINISHED"
  ).length
  const pendingRequests = requests.filter(
    (r) =>
      r.status === "PENDING" ||
      r.status === "DRAFT" ||
      r.status === "PENDING_JOB_CARD"
  ).length

  return (
    <div className="mx-auto max-w-7xl p-6 md:p-8 text-white space-y-8">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
        <div className="flex items-center gap-3.5">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-lime-400 text-black shadow-[0_0_24px_rgba(132,255,0,0.2)]">
            <Factory className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-3xl font-black tracking-tight text-white">
              Production Hub
            </h1>
            <p className="mt-0.5 text-sm text-zinc-400">
              Manage manufacturing demands, job card routing, stage execution, and batch processing.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <Link
            href="/production/requests/create"
            className="inline-flex items-center gap-2 rounded-xl border border-white/10 bg-white/[0.04] px-4 py-2.5 text-sm font-semibold text-zinc-200 transition-colors hover:bg-white/[0.08]"
          >
            <Plus className="h-4 w-4" />
            New Request
          </Link>
          <Link
            href="/production/job-cards/create"
            className="inline-flex items-center gap-2 rounded-xl bg-lime-400 px-4 py-2.5 text-sm font-semibold text-black transition-transform hover:scale-[1.02] active:scale-95 shadow-[0_0_20px_rgba(132,255,0,0.2)]"
          >
            <Play className="h-4 w-4 fill-black" />
            Create Job Card
          </Link>
        </div>
      </div>

      {/* KPI Stats */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-white/5 bg-[#0b1220]/80 p-5 backdrop-blur-md">
          <div className="flex items-center justify-between text-zinc-400">
            <span className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
              Total Job Cards
            </span>
            <ClipboardList className="h-4 w-4 text-zinc-400" />
          </div>
          <p className="mt-3 text-3xl font-black text-white">{totalJobCards}</p>
          <p className="mt-1 text-xs text-zinc-500">All registered job cards</p>
        </div>

        <div className="rounded-2xl border border-white/5 bg-[#0b1220]/80 p-5 backdrop-blur-md">
          <div className="flex items-center justify-between text-zinc-400">
            <span className="text-xs font-semibold uppercase tracking-wider text-amber-400">
              In Progress
            </span>
            <Clock className="h-4 w-4 text-amber-400" />
          </div>
          <p className="mt-3 text-3xl font-black text-amber-400">{inProgressCards}</p>
          <p className="mt-1 text-xs text-zinc-500">Actively on manufacturing floor</p>
        </div>

        <div className="rounded-2xl border border-white/5 bg-[#0b1220]/80 p-5 backdrop-blur-md">
          <div className="flex items-center justify-between text-zinc-400">
            <span className="text-xs font-semibold uppercase tracking-wider text-lime-400">
              Completed
            </span>
            <CheckCircle2 className="h-4 w-4 text-lime-400" />
          </div>
          <p className="mt-3 text-3xl font-black text-lime-400">{completedCards}</p>
          <p className="mt-1 text-xs text-zinc-500">Ready or routed to inspection</p>
        </div>

        <div className="rounded-2xl border border-white/5 bg-[#0b1220]/80 p-5 backdrop-blur-md">
          <div className="flex items-center justify-between text-zinc-400">
            <span className="text-xs font-semibold uppercase tracking-wider text-cyan-400">
              Pending Requests
            </span>
            <Layers className="h-4 w-4 text-cyan-400" />
          </div>
          <p className="mt-3 text-3xl font-black text-cyan-400">{pendingRequests}</p>
          <p className="mt-1 text-xs text-zinc-500">Awaiting job card creation</p>
        </div>
      </div>

      {/* Navigation Quick Cards */}
      <div className="grid gap-5 md:grid-cols-2">
        <Link
          href="/production/job-cards"
          className="group relative flex items-center justify-between rounded-2xl border border-white/5 bg-[#0b1220]/60 p-6 backdrop-blur-md transition-all duration-200 hover:border-lime-400/30 hover:bg-lime-400/[0.03]"
        >
          <div className="flex items-center gap-4">
            <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-lime-400/10 text-lime-400 border border-lime-400/20 group-hover:scale-105 transition-transform">
              <ClipboardList className="h-6 w-6" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-white group-hover:text-lime-400 transition-colors">
                Job Cards Directory
              </h2>
              <p className="text-xs text-zinc-400 mt-0.5">
                Inspect batch-stage execution, routing parameters, and machine progress.
              </p>
            </div>
          </div>
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-white/5 text-zinc-400 group-hover:bg-lime-400 group-hover:text-black transition-all">
            <ArrowRight className="h-4 w-4" />
          </div>
        </Link>

        <Link
          href="/production/requests"
          className="group relative flex items-center justify-between rounded-2xl border border-white/5 bg-[#0b1220]/60 p-6 backdrop-blur-md transition-all duration-200 hover:border-cyan-400/30 hover:bg-cyan-400/[0.03]"
        >
          <div className="flex items-center gap-4">
            <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-cyan-400/10 text-cyan-400 border border-cyan-400/20 group-hover:scale-105 transition-transform">
              <Layers className="h-6 w-6" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-white group-hover:text-cyan-400 transition-colors">
                Production Requests
              </h2>
              <p className="text-xs text-zinc-400 mt-0.5">
                Demand generated from Sales Orders or internal stocking buffers.
              </p>
            </div>
          </div>
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-white/5 text-zinc-400 group-hover:bg-cyan-400 group-hover:text-black transition-all">
            <ArrowRight className="h-4 w-4" />
          </div>
        </Link>
      </div>

      {/* Recent Job Cards Table */}
      <div className="rounded-2xl border border-white/5 bg-[#0b1220]/80 backdrop-blur-md overflow-hidden">
        <div className="flex items-center justify-between p-5 border-b border-white/5">
          <div>
            <h2 className="text-base font-bold text-white">Recent Job Cards</h2>
            <p className="text-xs text-zinc-400">
              Active production cards and batch assignments.
            </p>
          </div>
          <Link
            href="/production/job-cards"
            className="text-xs font-semibold text-lime-400 hover:underline flex items-center gap-1"
          >
            View All ({totalJobCards})
            <ArrowRight className="h-3 w-3" />
          </Link>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-white/5 bg-white/[0.02] text-xs uppercase tracking-wider text-zinc-400">
              <tr>
                <th className="py-3.5 px-5 font-semibold">Job Card</th>
                <th className="py-3.5 px-5 font-semibold">Product</th>
                <th className="py-3.5 px-5 font-semibold">Customer / Order</th>
                <th className="py-3.5 px-5 font-semibold text-right">Planned Qty</th>
                <th className="py-3.5 px-5 font-semibold">Status</th>
                <th className="py-3.5 px-5 font-semibold text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {jobCards.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-zinc-500">
                    No job cards recorded yet.
                  </td>
                </tr>
              ) : (
                jobCards.slice(0, 8).map((job) => (
                  <tr
                    key={job.id}
                    className="hover:bg-white/[0.02] transition-colors"
                  >
                    <td className="py-4 px-5 font-medium text-white">
                      <Link
                        href={`/production/job-cards/${job.id}`}
                        className="font-bold text-lime-400 hover:underline"
                      >
                        {job.job_card_number}
                      </Link>
                    </td>
                    <td className="py-4 px-5 text-zinc-300">
                      {job.product_name || "—"}
                    </td>
                    <td className="py-4 px-5 text-zinc-400">
                      {job.customer_name ? (
                        <span>
                          {job.customer_name}
                          {job.order_number && (
                            <span className="text-zinc-500 ml-1">
                              ({job.order_number})
                            </span>
                          )}
                        </span>
                      ) : (
                        job.order_number || "Internal Stock"
                      )}
                    </td>
                    <td className="py-4 px-5 text-right font-medium text-white">
                      {(Number(job.planned_quantity) || 0).toLocaleString()}
                    </td>
                    <td className="py-4 px-5">
                      <StatusBadge status={job.status} />
                    </td>
                    <td className="py-4 px-5 text-right">
                      <Link
                        href={`/production/job-cards/${job.id}`}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-zinc-300 hover:text-lime-400 transition-colors"
                      >
                        View
                        <ArrowRight className="h-3 w-3" />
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
