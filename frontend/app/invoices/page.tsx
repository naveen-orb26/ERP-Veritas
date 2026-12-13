import Link from "next/link"

import { InvoiceRowActions } from "@/components/invoices/invoice-row-actions"
import { AppShell } from "@/components/layout/app-shell"
import { getCustomers, type Customer } from "@/lib/api/customers"
import type { InvoiceFilters, SalesInvoice } from "@/lib/api/invoicing-client"
import { getInvoiceSummaryServer, getInvoicesServer } from "@/lib/api/invoicing-server"
import { requireRole } from "@/lib/auth/require-auth"
import { formatMoney } from "@/lib/format-money"

export const dynamic = "force-dynamic"

type Params = { [key: string]: string | string[] | undefined }

function first(value: string | string[] | undefined) {
  return typeof value === "string" ? value : ""
}

function positiveId(value: string) {
  return /^\d+$/.test(value) ? Number(value) : undefined
}

const VIEWS: { key: string; label: string; filters: InvoiceFilters }[] = [
  { key: "", label: "All", filters: {} },
  { key: "drafts", label: "To enter in Tally", filters: { draft_status: "DRAFT" } },
  { key: "unpaid", label: "Unpaid", filters: { draft_status: "POSTED_TO_TALLY", payment_status: "UNPAID" } },
  { key: "overdue", label: "Overdue", filters: { overdue: true } },
  { key: "paid", label: "Paid", filters: { payment_status: "PAID" } },
]

function paymentBadge(invoice: SalesInvoice) {
  if (invoice.draft_status === "DRAFT") {
    return <span className="rounded-full bg-amber-500/15 px-2 py-0.5 text-xs text-amber-300">Draft — not in Tally</span>
  }
  if (invoice.status === "PAID") {
    return (
      <span className="rounded-full bg-lime-500/15 px-2 py-0.5 text-xs text-lime-300">
        Paid{invoice.paid_on ? ` ${invoice.paid_on}` : ""}
      </span>
    )
  }
  if (invoice.days_overdue > 0) {
    return (
      <span className="rounded-full bg-rose-500/15 px-2 py-0.5 text-xs text-rose-300">
        Overdue {invoice.days_overdue} day{invoice.days_overdue === 1 ? "" : "s"}
      </span>
    )
  }
  if (!invoice.due_date) {
    return <span className="rounded-full bg-zinc-500/20 px-2 py-0.5 text-xs text-zinc-300">Unpaid — no credit days</span>
  }
  return <span className="rounded-full bg-sky-500/15 px-2 py-0.5 text-xs text-sky-300">Unpaid</span>
}

export default async function InvoicesPage({ searchParams }: { searchParams: Promise<Params> }) {
  const user = await requireRole("manager")
  const params = await searchParams

  const view = VIEWS.find((item) => item.key === first(params.view)) ?? VIEWS[0]
  const customer = positiveId(first(params.customer))
  const highlighted = positiveId(first(params.invoice))
  const filters: InvoiceFilters = { ...view.filters, customer }

  const [invoices, summary, customerData] = await Promise.all([
    getInvoicesServer(filters),
    getInvoiceSummaryServer({ customer }),
    getCustomers().catch(() => []),
  ])
  const customers: Customer[] = Array.isArray(customerData) ? customerData : customerData?.results ?? []

  const href = (next: { view?: string; customer?: number }) => {
    const query = new URLSearchParams()
    const v = next.view ?? view.key
    const c = "customer" in next ? next.customer : customer
    if (v) query.set("view", v)
    if (c) query.set("customer", String(c))
    return `/invoices${query.size ? `?${query.toString()}` : ""}`
  }

  const tiles = summary
    ? [
        { label: "To enter in Tally", count: summary.drafts, total: summary.drafts_total, view: "drafts", tone: "text-amber-300" },
        { label: "Unpaid", count: summary.unpaid, total: summary.unpaid_total, view: "unpaid", tone: "text-sky-300" },
        { label: "Overdue", count: summary.overdue, total: summary.overdue_total, view: "overdue", tone: "text-rose-300" },
        { label: "Paid", count: summary.paid, total: summary.paid_total, view: "paid", tone: "text-lime-300" },
      ]
    : []

  return (
    <AppShell user={user}>
      <div className="space-y-6 p-8 text-white">
        <div>
          <h1 className="text-3xl font-bold tracking-tight">Invoices</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Drafts made from dispatches, to be keyed into Tally. Once in Tally, the due date follows the customer&apos;s credit days;
            mark invoices paid here so reminders stop.
          </p>
        </div>

        {tiles.length > 0 && (
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {tiles.map((tile) => (
              <Link
                key={tile.view}
                href={href({ view: tile.view })}
                className={`rounded-2xl border p-4 transition hover:bg-white/[0.05] ${view.key === tile.view ? "border-lime-400/40 bg-white/[0.05]" : "border-white/10 bg-white/[0.03]"}`}
              >
                <div className="text-xs uppercase tracking-wide text-zinc-400">{tile.label}</div>
                <div className={`mt-1 text-2xl font-semibold ${tile.tone}`}>{tile.count}</div>
                <div className="text-sm text-zinc-300">{formatMoney(tile.total)}</div>
              </Link>
            ))}
          </div>
        )}
        {summary && Number(summary.no_due_date) > 0 && (
          <p className="text-sm text-amber-300">
            {summary.no_due_date} unpaid Tally invoice{summary.no_due_date === "1" ? " has" : "s have"} no due date: set credit days on the customer.
          </p>
        )}

        <div className="flex flex-wrap items-center gap-2">
          {VIEWS.map((item) => (
            <Link
              key={item.key || "all"}
              href={href({ view: item.key })}
              className={`rounded-lg px-3 py-1.5 text-sm ${view.key === item.key ? "bg-lime-500 font-semibold text-black" : "border border-white/10 text-zinc-300 hover:bg-white/5"}`}
            >
              {item.label}
            </Link>
          ))}
          <form className="ml-auto flex items-center gap-2" action="/invoices">
            {view.key && <input type="hidden" name="view" value={view.key} />}
            <select
              name="customer"
              defaultValue={customer ? String(customer) : ""}
              className="rounded-lg border border-white/10 bg-zinc-900 px-3 py-1.5 text-sm text-white"
            >
              <option value="">All customers</option>
              {customers.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
            <button type="submit" className="rounded-lg border border-white/10 px-3 py-1.5 text-sm text-zinc-200 hover:bg-white/5">
              Filter
            </button>
          </form>
        </div>

        <div className="overflow-x-auto rounded-2xl border border-white/10">
          <table className="min-w-full divide-y divide-white/10 text-sm">
            <thead className="bg-white/[0.03] text-left text-xs uppercase tracking-wide text-zinc-400">
              <tr>
                <th className="px-4 py-3 font-medium">Draft</th>
                <th className="px-4 py-3 font-medium">Customer</th>
                <th className="px-4 py-3 font-medium">Order / Dispatch</th>
                <th className="px-4 py-3 text-right font-medium">Total</th>
                <th className="px-4 py-3 font-medium">Tally invoice</th>
                <th className="px-4 py-3 font-medium">Due</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {invoices.length === 0 && (
                <tr>
                  <td colSpan={8} className="px-4 py-10 text-center text-zinc-500">
                    No invoices match this view.
                  </td>
                </tr>
              )}
              {invoices.map((invoice) => (
                <tr key={invoice.id} id={`invoice-${invoice.id}`} className={invoice.id === highlighted ? "bg-lime-500/10" : ""}>
                  <td className="px-4 py-3">
                    <div className="font-medium text-zinc-100">{invoice.invoice_number}</div>
                    <div className="text-xs text-zinc-500">{invoice.invoice_date}</div>
                  </td>
                  <td className="px-4 py-3 text-zinc-200">{invoice.customer_name}</td>
                  <td className="px-4 py-3">
                    {invoice.sales_order ? (
                      <Link href={`/sales/${invoice.sales_order}`} className="text-sky-300 hover:underline">
                        {invoice.sales_order_number}
                      </Link>
                    ) : (
                      "—"
                    )}
                    {invoice.dispatch && (
                      <div>
                        <Link href={`/dispatch/${invoice.dispatch}`} className="text-xs text-sky-300 hover:underline">
                          {invoice.dispatch_number}
                        </Link>
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right font-medium">{formatMoney(invoice.total_amount)}</td>
                  <td className="px-4 py-3">
                    {invoice.tally_invoice_number ? (
                      <>
                        <div className="text-zinc-100">{invoice.tally_invoice_number}</div>
                        <div className="text-xs text-zinc-500">{invoice.tally_invoice_date}</div>
                      </>
                    ) : (
                      <span className="text-zinc-500">—</span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    {invoice.due_date ?? <span className="text-zinc-500">—</span>}
                    {invoice.credit_days != null && <div className="text-xs text-zinc-500">{invoice.credit_days} days credit</div>}
                  </td>
                  <td className="px-4 py-3">{paymentBadge(invoice)}</td>
                  <td className="px-4 py-3">
                    <InvoiceRowActions invoice={invoice} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </AppShell>
  )
}
