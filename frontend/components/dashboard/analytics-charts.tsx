"use client"

import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts"

import type { SeriesPoint } from "@/lib/api/dashboard"

// Dark-mode categorical slots, validated on the card surface #13151a
// (dataviz validator: all checks pass). Order is fixed, never cycled.
const SERIES = { first: "#338ced", second: "#e76624" }
const SURFACE = "#13151a"
const GRID = "#303030"
const INK_SECONDARY = "#9c9c9c"
const INK_PRIMARY = "#efefef"

type Granularity = "day" | "week" | "month"

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

export function bucketLabel(bucket: string, granularity: Granularity, long = false) {
  const [year, month, day] = bucket.split("-").map(Number)
  if (granularity === "month") return `${MONTHS[month - 1]} ${long ? year : String(year).slice(2)}`
  const text = `${day} ${MONTHS[month - 1]}`
  return granularity === "week" ? (long ? `Week of ${text} ${year}` : text) : long ? `${text} ${year}` : text
}

const units = (value: number) => value.toLocaleString("en-IN")
const rupees = (value: number) =>
  `₹${value.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`
const compactRupees = (value: number) =>
  `₹${new Intl.NumberFormat("en-IN", { notation: "compact", maximumFractionDigits: 1 }).format(value)}`

function Legend({ items }: { items: { label: string; color: string }[] }) {
  return (
    <div className="mb-3 flex flex-wrap gap-4 text-xs text-zinc-400">
      {items.map((item) => (
        <span key={item.label} className="flex items-center gap-2">
          <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: item.color }} />
          {item.label}
        </span>
      ))}
    </div>
  )
}

type TooltipRow = { label: string; color: string; value: string }

function TooltipBox({ title, rows }: { title: string; rows: TooltipRow[] }) {
  return (
    <div className="rounded-lg border border-white/10 bg-[#1b1d22] px-3 py-2 text-xs shadow-lg">
      <div className="mb-1 font-medium" style={{ color: INK_PRIMARY }}>
        {title}
      </div>
      {rows.map((row) => (
        <div key={row.label} className="flex items-center justify-between gap-6" style={{ color: INK_SECONDARY }}>
          <span className="flex items-center gap-2">
            <span className="inline-block h-2 w-2 rounded-sm" style={{ background: row.color }} />
            {row.label}
          </span>
          <span style={{ color: INK_PRIMARY }}>{row.value}</span>
        </div>
      ))}
    </div>
  )
}

function TableView({ headers, rows }: { headers: string[]; rows: (string | number)[][] }) {
  return (
    <details className="mt-3 text-xs text-zinc-400">
      <summary className="cursor-pointer select-none hover:text-zinc-200">Show as table</summary>
      <div className="mt-2 max-h-64 overflow-auto">
        <table className="min-w-full">
          <thead>
            <tr className="text-left text-zinc-500">
              {headers.map((header) => (
                <th key={header} className="py-1 pr-4 font-medium">
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-white/5">
            {rows.map((row, index) => (
              <tr key={index}>
                {row.map((cell, i) => (
                  <td key={i} className={`py-1 pr-4 ${i ? "text-right text-zinc-200" : ""}`}>
                    {cell}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

const axisProps = {
  stroke: GRID,
  tick: { fill: INK_SECONDARY, fontSize: 11 },
  tickLine: false,
} as const

type ChartTooltipProps = { active?: boolean; payload?: readonly { payload?: unknown }[] }

/** The data point under the cursor, or null when the tooltip is hidden. */
function hovered<T>(props: ChartTooltipProps): T | null {
  return props.active && props.payload?.length ? ((props.payload[0].payload as T) ?? null) : null
}

/** Units ordered vs dispatched per bucket: two lines, one axis. */
export function OrderFlowChart({ series, granularity }: { series: SeriesPoint[]; granularity: Granularity }) {
  const lastIndex = series.length - 1
  // End labels name the lines only when their ends sit well apart; otherwise
  // they would collide and the legend alone identifies them.
  const top = Math.max(1, ...series.map((p) => Math.max(p.ordered_units, p.dispatched_units)))
  const last = series[lastIndex]
  const labelsFit = !!last && Math.abs(last.ordered_units - last.dispatched_units) / top >= 0.08
  const endLabel = (name: string) =>
    function EndLabel(props: { x?: number | string; y?: number | string; index?: number }) {
      if (!labelsFit || props.index !== lastIndex) return null
      return (
        <text x={Number(props.x) + 6} y={Number(props.y) + 4} fontSize={11} fill={INK_SECONDARY}>
          {name}
        </text>
      )
    }
  return (
    <div>
      <Legend
        items={[
          { label: "Ordered", color: SERIES.first },
          { label: "Dispatched", color: SERIES.second },
        ]}
      />
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={series} margin={{ top: 8, right: labelsFit ? 72 : 12, bottom: 0, left: 0 }}>
            <CartesianGrid stroke={GRID} strokeWidth={1} vertical={false} />
            <XAxis dataKey="bucket" {...axisProps} tickFormatter={(b) => bucketLabel(b, granularity)} minTickGap={24} />
            <YAxis {...axisProps} axisLine={false} width={56} tickFormatter={(v) => units(Number(v))} allowDecimals={false} />
            <Tooltip
              cursor={{ stroke: INK_SECONDARY, strokeWidth: 1 }}
              content={(props: ChartTooltipProps) => {
                const p = hovered<SeriesPoint>(props)
                return p ? (
                  <TooltipBox
                    title={bucketLabel(p.bucket, granularity, true)}
                    rows={[
                      { label: "Ordered", color: SERIES.first, value: `${units(p.ordered_units)} units` },
                      { label: "Dispatched", color: SERIES.second, value: `${units(p.dispatched_units)} units` },
                    ]}
                  />
                ) : null
              }}
            />
            <Line
              type="linear"
              dataKey="ordered_units"
              stroke={SERIES.first}
              strokeWidth={2}
              strokeLinecap="round"
              strokeLinejoin="round"
              dot={false}
              activeDot={{ r: 4, stroke: SURFACE, strokeWidth: 2 }}
              label={endLabel("Ordered")}
              isAnimationActive={false}
            />
            <Line
              type="linear"
              dataKey="dispatched_units"
              stroke={SERIES.second}
              strokeWidth={2}
              strokeLinecap="round"
              strokeLinejoin="round"
              dot={false}
              activeDot={{ r: 4, stroke: SURFACE, strokeWidth: 2 }}
              label={endLabel("Dispatched")}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <TableView
        headers={["Period", "Ordered", "Dispatched"]}
        rows={series.map((p) => [bucketLabel(p.bucket, granularity, true), units(p.ordered_units), units(p.dispatched_units)])}
      />
    </div>
  )
}

/** Inspected units per bucket, accepted + rejected stacked (one whole). */
export function QualityChart({ series, granularity }: { series: SeriesPoint[]; granularity: Granularity }) {
  return (
    <div>
      <Legend
        items={[
          { label: "Accepted", color: SERIES.first },
          { label: "Rejected", color: SERIES.second },
        ]}
      />
      <div className="h-64">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={series} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke={GRID} strokeWidth={1} vertical={false} />
            <XAxis dataKey="bucket" {...axisProps} tickFormatter={(b) => bucketLabel(b, granularity)} minTickGap={24} />
            <YAxis {...axisProps} axisLine={false} width={56} tickFormatter={(v) => units(Number(v))} allowDecimals={false} />
            <Tooltip
              cursor={{ fill: "rgba(255,255,255,0.04)" }}
              content={(props: ChartTooltipProps) => {
                const p = hovered<SeriesPoint>(props)
                if (!p) return null
                const total = p.accepted_units + p.rejected_units
                return (
                  <TooltipBox
                    title={bucketLabel(p.bucket, granularity, true)}
                    rows={[
                      { label: "Accepted", color: SERIES.first, value: units(p.accepted_units) },
                      {
                        label: "Rejected",
                        color: SERIES.second,
                        value: `${units(p.rejected_units)}${total ? ` (${((p.rejected_units * 100) / total).toFixed(1)}%)` : ""}`,
                      },
                    ]}
                  />
                )
              }}
            />
            <Bar dataKey="accepted_units" stackId="q" fill={SERIES.first} maxBarSize={24} stroke={SURFACE} strokeWidth={2} isAnimationActive={false} />
            <Bar
              dataKey="rejected_units"
              stackId="q"
              fill={SERIES.second}
              maxBarSize={24}
              radius={[4, 4, 0, 0]}
              stroke={SURFACE}
              strokeWidth={2}
              isAnimationActive={false}
            />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <TableView
        headers={["Period", "Accepted", "Rejected"]}
        rows={series.map((p) => [bucketLabel(p.bucket, granularity, true), units(p.accepted_units), units(p.rejected_units)])}
      />
    </div>
  )
}

/** Invoice draft value (before GST) per bucket: one series, no legend. */
export function InvoicedChart({ series, granularity }: { series: SeriesPoint[]; granularity: Granularity }) {
  const data = series.map((p) => ({ ...p, value: Number(p.invoiced_value) || 0 }))
  return (
    <div>
      <div className="h-56">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid stroke={GRID} strokeWidth={1} vertical={false} />
            <XAxis dataKey="bucket" {...axisProps} tickFormatter={(b) => bucketLabel(b, granularity)} minTickGap={24} />
            <YAxis {...axisProps} axisLine={false} width={64} tickFormatter={(v) => compactRupees(Number(v))} />
            <Tooltip
              cursor={{ fill: "rgba(255,255,255,0.04)" }}
              content={(props: ChartTooltipProps) => {
                const p = hovered<SeriesPoint & { value: number }>(props)
                return p ? (
                  <TooltipBox
                    title={bucketLabel(p.bucket, granularity, true)}
                    rows={[{ label: "Invoiced (before GST)", color: SERIES.first, value: rupees(p.value) }]}
                  />
                ) : null
              }}
            />
            <Bar dataKey="value" fill={SERIES.first} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <TableView
        headers={["Period", "Invoiced (before GST)"]}
        rows={data.map((p) => [bucketLabel(p.bucket, granularity, true), rupees(p.value)])}
      />
    </div>
  )
}
