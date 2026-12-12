type SubStage = {
  total_batches: number
  completed_batches: number
  remaining_batches: number
  completion_percentage: number
  is_complete: boolean
}

type Props = {
  progress: {
    total_batches: number
    completed_batches: number
    remaining_batches: number
    completion_percentage: number
    production?: SubStage
    inspection?: SubStage
    packing?: SubStage
    overall?: {
      status: string
      status_display: string
      completion_percentage: number
      is_fully_completed: boolean
    }
  }
}

export default function ProgressSummaryCard({
  progress,
}: Props) {
  const prod = progress.production ?? {
    total_batches: progress.total_batches,
    completed_batches: progress.completed_batches,
    remaining_batches: progress.remaining_batches,
    completion_percentage: progress.completion_percentage,
    is_complete: progress.completion_percentage === 100 && progress.total_batches > 0,
  }

  const insp = progress.inspection
  const pack = progress.packing
  const overall = progress.overall

  return (
    <div
      className="
        rounded-xl
        border
        border-zinc-800
        bg-zinc-900/60
        p-6
      "
    >
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
        <div>
          <h2
            className="
              text-lg
              font-semibold
            "
          >
            Progress & Completion
          </h2>
          <p
            className="
              mt-1
              text-sm
              text-zinc-400
            "
          >
            End-to-end execution across production, inspection, and packing phases.
          </p>
        </div>

        {overall && (
          <span
            className="
              inline-flex
              items-center
              gap-2
              self-start
              rounded-full
              border
              border-zinc-700
              bg-zinc-800/80
              px-3
              py-1
              text-xs
              font-medium
              text-zinc-300
            "
          >
            <span
              className={`h-2 w-2 rounded-full ${
                overall.is_fully_completed
                  ? "bg-green-400"
                  : overall.status === "INSPECTION_COMPLETE"
                  ? "bg-cyan-400"
                  : overall.status === "PRODUCTION_COMPLETE"
                  ? "bg-yellow-400"
                  : "bg-blue-400"
              }`}
            />
            Overall: {overall.status_display}
          </span>
        )}
      </div>

      {/* Phase 1: Production (Manufacturing Level POV) */}
      <div className="mt-6 rounded-lg border border-zinc-800/80 bg-zinc-950/40 p-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-blue-900/40 text-xs font-bold text-blue-400">
              1
            </span>
            <span className="text-sm font-medium text-white">
              Production Phase
            </span>
          </div>
          <span className="text-xs font-medium text-zinc-400">
            {prod.completed_batches} / {prod.total_batches} batches ({prod.completion_percentage}%)
          </span>
        </div>

        <div className="mt-3 h-2 overflow-hidden rounded-full bg-zinc-800">
          <div
            className={`h-full rounded-full transition-all ${
              prod.is_complete ? "bg-green-500" : "bg-blue-500"
            }`}
            style={{ width: `${prod.completion_percentage}%` }}
          />
        </div>
      </div>

      {/* Phase 2: Completion Sub-stages (Inspection & Packing) */}
      {(insp || pack) && (
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          {/* Sub-stage A: Quality Inspection */}
          {insp && (
            <div className="rounded-lg border border-zinc-800/80 bg-zinc-950/40 p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="flex h-5 w-5 items-center justify-center rounded-full bg-cyan-900/40 text-[10px] font-bold text-cyan-400">
                    A
                  </span>
                  <span className="text-xs font-medium uppercase tracking-wide text-zinc-300">
                    Inspection Sub-stage
                  </span>
                </div>
                <span
                  className={`text-xs font-semibold ${
                    insp.is_complete ? "text-green-400" : "text-cyan-400"
                  }`}
                >
                  {insp.completed_batches} / {insp.total_batches}
                </span>
              </div>

              <div className="mt-3 h-2 overflow-hidden rounded-full bg-zinc-800">
                <div
                  className="h-full rounded-full bg-cyan-500 transition-all"
                  style={{ width: `${insp.completion_percentage}%` }}
                />
              </div>

              <p className="mt-2 text-right text-[11px] text-zinc-500">
                {insp.is_complete ? "All batches inspected" : `${insp.remaining_batches} batches awaiting inspection`}
              </p>
            </div>
          )}

          {/* Sub-stage B: Packing */}
          {pack && (
            <div className="rounded-lg border border-zinc-800/80 bg-zinc-950/40 p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <span className="flex h-5 w-5 items-center justify-center rounded-full bg-purple-900/40 text-[10px] font-bold text-purple-400">
                    B
                  </span>
                  <span className="text-xs font-medium uppercase tracking-wide text-zinc-300">
                    Packing Sub-stage
                  </span>
                </div>
                <span
                  className={`text-xs font-semibold ${
                    pack.is_complete ? "text-green-400" : "text-purple-400"
                  }`}
                >
                  {pack.completed_batches} / {pack.total_batches}
                </span>
              </div>

              <div className="mt-3 h-2 overflow-hidden rounded-full bg-zinc-800">
                <div
                  className="h-full rounded-full bg-purple-500 transition-all"
                  style={{ width: `${pack.completion_percentage}%` }}
                />
              </div>

              <p className="mt-2 text-right text-[11px] text-zinc-500">
                {pack.is_complete ? "All packets packed" : `${pack.remaining_batches} batches awaiting packing`}
              </p>
            </div>
          )}
        </div>
      )}

      {/* Numerical Metrics */}
      <div
        className="
          mt-6
          grid
          gap-4
          grid-cols-3
        "
      >
        <SummaryItem
          label="Total Batches"
          value={progress.total_batches}
        />

        <SummaryItem
          label="Production Done"
          value={prod.completed_batches}
          highlight="text-green-400"
        />

        <SummaryItem
          label="Remaining Prod"
          value={prod.remaining_batches}
          highlight={prod.remaining_batches > 0 ? "text-yellow-400" : "text-zinc-400"}
        />
      </div>
    </div>
  )
}

function SummaryItem({
  label,
  value,
  highlight = "text-white",
}: {
  label: string
  value: number
  highlight?: string
}) {
  return (
    <div
      className="
        rounded-lg
        border
        border-zinc-800
        bg-zinc-950/40
        p-4
        text-center
      "
    >
      <p
        className="
          text-xs
          uppercase
          tracking-wide
          text-zinc-500
        "
      >
        {label}
      </p>

      <p
        className={`
          mt-2
          text-2xl
          font-bold
          ${highlight}
        `}
      >
        {value}
      </p>
    </div>
  )
}