import Link from "next/link"

import { LocalTime } from "@/components/activity/local-time"
import { InvoicedChart, OrderFlowChart, QualityChart } from "@/components/dashboard/analytics-charts"
import { SetupChecklist } from "@/components/dashboard/setup-checklist"
import { AppShell } from "@/components/layout/app-shell"
import { RoleWorkspace } from "@/components/layout/role-workspace"
import { getActivityLogs } from "@/lib/api/activity-log-server"
import { getSetupStatus } from "@/lib/api/company-server"
import { getDashboardAnalytics, type AnalyticsRange, type PeriodTotals } from "@/lib/api/dashboard"
import { requireAuth } from "@/lib/auth/require-auth"
import { canViewAnalytics } from "@/lib/auth/roles"

export const dynamic = "force-dynamic"

const RANGES: { key: AnalyticsRange; label: string }[] = [
  { key: "30d", label: "30 days" },
  { key: "90d", label: "90 days" },
  { key: "12m", label: "12 months" },
  { key: "fy", label: "This financial year" },
]

// Status keys -> readable labels (backend choices, incl. legacy values in data).
const STATUS_LABELS: Record<string, string> = {
  DRAFT: "Draft",
  READY: "Ready",
  PLANNED: "Planned",
  IN_PROGRESS: "In progress",
  PRODUCTION_COMPLETE: "Production complete",
  INSPECTION_COMPLETE: "Inspection complete",
  PACKING_COMPLETE: "Packing complete",
  COMPLETED: "Completed",
  ON_HOLD: "On hold",
  CANCELLED: "Cancelled",
}

const num = (value: string | number | null | undefined) => Number(value ?? 0) || 0
const units = (value: number) => value.toLocaleString("en-IN")
const rupees = (value: string | number) =>
  `₹${num(value).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`
const compactRupees = (value: string | number) =>
  `₹${new Intl.NumberFormat("en-IN", { notation: "compact", maximumFractionDigits: 1 }).format(num(value))}`

/** Signed change vs the previous period; colour = direction × whether up is good. */
function Delta({
  current,
  previous,
  upIsGood = true,
  points = false,
  compare,
}: {
  current: number
  previous: number
  upIsGood?: boolean
  points?: boolean
  compare: string
}) {
  const diff = current - previous
  if (diff === 0) return <p className="text-xs text-zinc-500">No change {compare}</p>
  const good = diff > 0 === upIsGood
  const text = points
    ? `${diff > 0 ? "+" : ""}${diff.toFixed(2)} pts`
    : previous
      ? `${diff > 0 ? "+" : ""}${((diff * 100) / previous).toFixed(1)}%`
      : "new"
  return (
    <p className="text-xs text-zinc-500">
      <span className={good ? "text-lime-300" : "text-rose-300"}>
        {diff > 0 ? "▲" : "▼"} {text}
      </span>{" "}
      {compare}
    </p>
  )
}

function Tile({
  label,
  value,
  detail,
  children,
  href,
}: {
  label: string
  value: string
  detail?: string
  children?: React.ReactNode
  href?: string
}) {
  const body = (
    <>
      <p className="text-xs text-zinc-400">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-white">{value}</p>
      {detail && <p className="mt-0.5 text-xs text-zinc-400">{detail}</p>}
      <div className="mt-2">{children}</div>
    </>
  )
  const className = "rounded-2xl border border-white/10 bg-white/[0.03] p-4"
  return href ? (
    <Link href={href} className={`${className} block transition hover:bg-white/[0.05]`}>
      {body}
    </Link>
  ) : (
    <div className={className}>{body}</div>
  )
}

function Panel({ title, subtitle, children, className = "" }: { title: string; subtitle?: string; children: React.ReactNode; className?: string }) {
  return (
    <section className={`rounded-2xl border border-white/10 bg-white/[0.03] p-5 ${className}`}>
      <h2 className="text-base font-semibold text-white">{title}</h2>
      {subtitle && <p className="mb-4 mt-0.5 text-xs text-zinc-400">{subtitle}</p>}
      {children}
    </section>
  )
}

function rate(totals: PeriodTotals) {
  return totals.rejection_rate == null ? null : num(totals.rejection_rate)
}

export default async function HomePage({
  searchParams,
}: {
  searchParams: Promise<{ [key: string]: string | string[] | undefined }>
}) {
  const user = await requireAuth()
  const { denied, range: rangeParam } = await searchParams

  // Statistics and company performance: board and admin only (D5).
  if (!canViewAnalytics(user.role)) {
    return (
      <AppShell user={user}>
        <RoleWorkspace email={user.email} role={user.role} denied={typeof denied === "string" ? denied : undefined} />
      </AppShell>
    )
  }

  const range = RANGES.find((r) => r.key === rangeParam)?.key ?? "30d"
  const [data, activity, setup] = await Promise.all([
    getDashboardAnalytics(range),
    getActivityLogs({ page: "1", page_size: "8" }).catch(() => ({ results: [] })),
    getSetupStatus().catch(() => null),
  ])
  const { period, totals, previous, series, snapshot } = data
  const compare = period.compare_label
  const currentRate = rate(totals)
  const previousRate = rate(previous)

  return (
    <AppShell user={user}>
      <div className="space-y-6 p-8 text-white">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-3xl font-bold tracking-tight">Dashboard</h1>
            <p className="mt-1 text-sm text-zinc-400">
              {period.label}: {period.start} to {period.end}. Every figure comes from orders, inspections, dispatches and invoice
              drafts as recorded.
            </p>
          </div>
          <nav className="flex flex-wrap gap-2" aria-label="Period">
            {RANGES.map((item) => (
              <Link
                key={item.key}
                href={item.key === "30d" ? "/" : `/?range=${item.key}`}
                className={`rounded-lg px-3 py-1.5 text-sm ${range === item.key ? "bg-lime-500 font-semibold text-black" : "border border-white/10 text-zinc-300 hover:bg-white/5"}`}
              >
                {item.label}
              </Link>
            ))}
          </nav>
        </div>

        {setup && <SetupChecklist status={setup} currentRole={user.role} />}

        {/* Period figures */}
        <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Tile
            label="Orders booked (before GST)"
            value={compactRupees(totals.orders_value)}
            detail={`${units(totals.orders_count)} orders · ${units(totals.orders_units)} units`}
            href="/sales"
          >
            <Delta current={num(totals.orders_value)} previous={num(previous.orders_value)} compare={compare} />
          </Tile>
          <Tile
            label="Units dispatched"
            value={units(totals.dispatched_units)}
            detail={`${units(totals.dispatch_count)} dispatches left the factory`}
            href="/dispatch"
          >
            <Delta current={totals.dispatched_units} previous={previous.dispatched_units} compare={compare} />
          </Tile>
          <Tile
            label="Invoiced (before GST)"
            value={compactRupees(totals.invoiced_value)}
            detail={`${units(totals.invoice_count)} invoice drafts`}
            href="/invoices"
          >
            <Delta current={num(totals.invoiced_value)} previous={num(previous.invoiced_value)} compare={compare} />
          </Tile>
          <Tile
            label="Rejection rate"
            value={currentRate == null ? "—" : `${currentRate.toFixed(2)}%`}
            detail={`${units(totals.rejected_units)} rejected of ${units(totals.accepted_units + totals.rejected_units)} inspected`}
            href="/inspection"
          >
            {currentRate != null && previousRate != null ? (
              <Delta current={currentRate} previous={previousRate} upIsGood={false} points compare={compare} />
            ) : (
              <p className="text-xs text-zinc-500">{currentRate == null ? "No inspections in this period" : `No inspections ${compare.replace("vs ", "in ")}`}</p>
            )}
          </Tile>
        </section>

        {/* Current state */}
        <div>
          <h2 className="mb-3 text-xs font-medium uppercase tracking-wide text-zinc-500">Right now</h2>
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
            <Tile
              label="Open order backlog"
              value={`${units(snapshot.backlog.units)} units`}
              detail={`${compactRupees(snapshot.backlog.value)} · ${snapshot.backlog.lines} lines`}
              href="/sales"
            >
              <p className={`text-xs ${snapshot.backlog.late_lines ? "text-rose-300" : "text-zinc-500"}`}>
                {snapshot.backlog.late_lines
                  ? `${snapshot.backlog.late_lines} lines past delivery date (${units(snapshot.backlog.late_units)} units)`
                  : "Nothing past its delivery date"}
              </p>
            </Tile>
            <Tile
              label="Active job cards"
              value={units(snapshot.production.active_job_cards)}
              detail={`${units(snapshot.production.active_planned_units)} units planned`}
              href="/production"
            />
            <Tile
              label="Finished stock"
              value={`${units(snapshot.finished_stock.in_stock)} units`}
              detail={`${units(snapshot.finished_stock.reserved)} reserved for orders`}
              href="/stock"
            />
            <Tile
              label="Receivables (Tally invoices)"
              value={compactRupees(snapshot.receivables.unpaid_total)}
              detail={`${snapshot.receivables.unpaid_count} unpaid`}
              href="/invoices?view=unpaid"
            >
              <p className={`text-xs ${snapshot.receivables.overdue_count ? "text-rose-300" : "text-zinc-500"}`}>
                {snapshot.receivables.overdue_count
                  ? `${rupees(snapshot.receivables.overdue_total)} overdue (${snapshot.receivables.overdue_count})`
                  : "Nothing overdue"}
              </p>
            </Tile>
            <Tile label="Needs attention" value={String(snapshot.drafts_to_enter + snapshot.alerts.low_stock + snapshot.alerts.material_shortage)} href="/alerts">
              <ul className="space-y-0.5 text-xs text-zinc-400">
                <li>{snapshot.drafts_to_enter} invoice drafts to enter in Tally</li>
                <li>{snapshot.alerts.low_stock} raw materials at or below minimum</li>
                <li>{snapshot.alerts.material_shortage} job card material shortages</li>
              </ul>
            </Tile>
          </section>
        </div>

        <section className="grid gap-6 xl:grid-cols-2">
          <Panel title="Units ordered and dispatched" subtitle={`Per ${period.granularity}, by order date and dispatch date`}>
            <OrderFlowChart series={series} granularity={period.granularity} />
          </Panel>
          <Panel title="Inspection results" subtitle={`Units accepted and rejected per ${period.granularity}, by inspection date`}>
            <QualityChart series={series} granularity={period.granularity} />
          </Panel>
        </section>

        <section className="grid gap-6 xl:grid-cols-3">
          <Panel title="Invoiced value" subtitle={`Invoice drafts per ${period.granularity}, before GST`} className="xl:col-span-2">
            <InvoicedChart series={series} granularity={period.granularity} />
          </Panel>
          <Panel title="Job cards by status" subtitle="All job cards, as of now">
            <ul className="space-y-2 text-sm">
              {Object.entries(snapshot.production.job_cards_by_status)
                .sort((a, b) => b[1] - a[1])
                .map(([status, count]) => (
                  <li key={status} className="flex justify-between border-b border-white/5 pb-1">
                    <span className="text-zinc-300">{STATUS_LABELS[status] ?? status}</span>
                    <span className="text-zinc-100">{count}</span>
                  </li>
                ))}
            </ul>
          </Panel>
        </section>

        <section className="grid gap-6 xl:grid-cols-2">
          <Panel title="Top customers" subtitle={`${period.label}, by order value before GST`}>
            {data.top_customers.length === 0 ? (
              <p className="text-sm text-zinc-500">No orders in this period.</p>
            ) : (
              <table className="min-w-full text-sm">
                <thead className="text-left text-xs text-zinc-500">
                  <tr>
                    <th className="pb-2 font-medium">Customer</th>
                    <th className="pb-2 text-right font-medium">Orders</th>
                    <th className="pb-2 text-right font-medium">Units ordered</th>
                    <th className="pb-2 text-right font-medium">Dispatched</th>
                    <th className="pb-2 text-right font-medium">Value</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5">
                  {data.top_customers.map((row) => (
                    <tr key={row.customer_id}>
                      <td className="py-1.5">
                        <Link href={`/customers/${row.customer_id}`} className="text-sky-300 hover:underline">
                          {row.customer}
                        </Link>
                      </td>
                      <td className="py-1.5 text-right">{row.orders}</td>
                      <td className="py-1.5 text-right">{units(row.units)}</td>
                      <td className="py-1.5 text-right">{units(row.dispatched)}</td>
                      <td className="py-1.5 text-right">{rupees(row.value)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Panel>
          <Panel title="Products" subtitle={`${period.label}: units ordered and inspection results`}>
            {data.top_products.length === 0 ? (
              <p className="text-sm text-zinc-500">No orders or inspections in this period.</p>
            ) : (
              <table className="min-w-full text-sm">
                <thead className="text-left text-xs text-zinc-500">
                  <tr>
                    <th className="pb-2 font-medium">Product</th>
                    <th className="pb-2 text-right font-medium">Ordered</th>
                    <th className="pb-2 text-right font-medium">Accepted</th>
                    <th className="pb-2 text-right font-medium">Rejected</th>
                    <th className="pb-2 text-right font-medium">Rejection</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-white/5">
                  {data.top_products.map((row) => (
                    <tr key={row.product_id}>
                      <td className="py-1.5">
                        <Link href={`/products/${row.product_id}`} className="text-sky-300 hover:underline">
                          {row.name}
                        </Link>
                        <div className="text-xs text-zinc-500">{row.sr_number}</div>
                      </td>
                      <td className="py-1.5 text-right">{units(row.ordered_units)}</td>
                      <td className="py-1.5 text-right">{units(row.accepted)}</td>
                      <td className="py-1.5 text-right">{units(row.rejected)}</td>
                      <td className="py-1.5 text-right">{row.rejection_rate == null ? "—" : `${num(row.rejection_rate).toFixed(2)}%`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Panel>
        </section>

        <section className="grid gap-6 xl:grid-cols-3">
          <Panel title="Oldest open order lines" subtitle="Still to dispatch, earliest delivery date first" className="xl:col-span-2">
            {snapshot.backlog.oldest.length === 0 ? (
              <p className="text-sm text-zinc-500">Every order line is fully dispatched.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full text-sm">
                  <thead className="text-left text-xs text-zinc-500">
                    <tr>
                      <th className="pb-2 font-medium">Order</th>
                      <th className="pb-2 font-medium">Customer / product</th>
                      <th className="pb-2 text-right font-medium">Target</th>
                      <th className="pb-2 text-right font-medium">Dispatched</th>
                      <th className="pb-2 text-right font-medium">Remaining</th>
                      <th className="pb-2 text-right font-medium">Due</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/5">
                    {snapshot.backlog.oldest.map((row) => (
                      <tr key={row.line}>
                        <td className="py-1.5">
                          <Link href={`/sales/${row.sales_order}`} className="text-sky-300 hover:underline">
                            {row.order_number}
                          </Link>
                        </td>
                        <td className="py-1.5">
                          <div className="text-zinc-200">{row.customer}</div>
                          <div className="text-xs text-zinc-500">{row.product}</div>
                        </td>
                        <td className="py-1.5 text-right">{units(row.target)}</td>
                        <td className="py-1.5 text-right">{units(row.dispatched)}</td>
                        <td className="py-1.5 text-right">{units(row.remaining)}</td>
                        <td className="py-1.5 text-right">
                          {row.due_date ?? "—"}
                          {row.days_late > 0 && <div className="text-xs text-rose-300">{row.days_late} days late</div>}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Panel>
          <Panel title="Finished stock by product" subtitle="Units in stock and reserved, as of now">
            {data.stock_by_product.length === 0 ? (
              <p className="text-sm text-zinc-500">No finished stock.</p>
            ) : (
              <ul className="space-y-2 text-sm">
                {data.stock_by_product.map((row) => (
                  <li key={row.product_id} className="border-b border-white/5 pb-1.5">
                    <div className="flex justify-between">
                      <span className="text-zinc-200">{row.name}</span>
                      <span>{units(row.in_stock)}</span>
                    </div>
                    <div className="flex justify-between text-xs text-zinc-500">
                      <span>{row.sr_number}</span>
                      <span>{row.reserved ? `${units(row.reserved)} reserved` : `${row.packets} packets`}</span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </section>

        <Panel title="Recent activity" subtitle="Latest changes in the ERP">
          <ul className="divide-y divide-white/5 text-sm">
            {activity.results.map((entry) => (
              <li key={entry.id} className="flex flex-wrap items-baseline justify-between gap-2 py-2">
                <span className="text-zinc-200">{entry.description}</span>
                <span className="text-xs text-zinc-500">
                  {entry.user_email ?? "system"} · <LocalTime iso={entry.timestamp} />
                </span>
              </li>
            ))}
          </ul>
          <Link href="/activity" className="mt-3 inline-block text-xs text-sky-300 hover:underline">
            Open the activity log
          </Link>
        </Panel>
      </div>
    </AppShell>
  )
}
