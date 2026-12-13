import type { WarehouseSerializer } from "@/lib/api/generated-types"
import { unstable_rethrow } from "next/navigation"
import Link from "next/link"
import { getWarehousesServer } from "@/lib/api/warehouses-server"
import { Warehouse as WarehouseIcon, Building2, Package, CheckCircle2, XCircle } from "lucide-react"

export const dynamic = "force-dynamic"

export default async function WarehousesPage() {
  let warehouses: WarehouseSerializer[] = []

  try {
    warehouses = await getWarehousesServer()
  } catch (e) {
    unstable_rethrow(e)
    console.error("Failed to load warehouses:", e)
  }

  const rawMaterialWarehouses = warehouses.filter(
    (w) => w.warehouse_type === "RAW_MATERIAL"
  ).length
  const finishedGoodWarehouses = warehouses.filter(
    (w) => w.warehouse_type === "FINISHED_GOOD"
  ).length

  return (
    <div className="mx-auto max-w-7xl p-6 md:p-8 text-white space-y-8">
      {/* Header */}
      <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
        <div className="flex items-center gap-3.5">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-lime-400 text-black shadow-[0_0_24px_rgba(132,255,0,0.2)]">
            <WarehouseIcon className="h-6 w-6" />
          </div>
          <div>
            <h1 className="text-3xl font-black tracking-tight text-white">
              Warehouses
            </h1>
            <p className="mt-0.5 text-sm text-zinc-400">
              Storage locations for raw materials and finished goods inventory.
            </p>
          </div>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-white/5 bg-[#0b1220]/80 p-5 backdrop-blur-md">
          <p className="text-xs font-semibold uppercase tracking-wider text-zinc-400">
            Total Facilities
          </p>
          <p className="mt-3 text-3xl font-black text-white">{warehouses.length}</p>
          <p className="mt-1 text-xs text-zinc-500">Configured storage zones</p>
        </div>

        <div className="rounded-2xl border border-white/5 bg-[#0b1220]/80 p-5 backdrop-blur-md">
          <p className="text-xs font-semibold uppercase tracking-wider text-lime-400">
            Raw Material Warehouses
          </p>
          <p className="mt-3 text-3xl font-black text-lime-400">{rawMaterialWarehouses}</p>
          <p className="mt-1 text-xs text-zinc-500">Material receipt and staging</p>
        </div>

        <div className="rounded-2xl border border-white/5 bg-[#0b1220]/80 p-5 backdrop-blur-md">
          <p className="text-xs font-semibold uppercase tracking-wider text-cyan-400">
            Finished Goods Warehouses
          </p>
          <p className="mt-3 text-3xl font-black text-cyan-400">{finishedGoodWarehouses}</p>
          <p className="mt-1 text-xs text-zinc-500">Packaged stock and dispatch</p>
        </div>
      </div>

      {/* Warehouses Table */}
      <div className="rounded-2xl border border-white/5 bg-[#0b1220]/80 backdrop-blur-md overflow-hidden">
        <div className="p-5 border-b border-white/5">
          <h2 className="text-base font-bold text-white">Warehouse Directory</h2>
          <p className="text-xs text-zinc-400">Active storage sites and operational status.</p>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-white/5 bg-white/[0.02] text-xs uppercase tracking-wider text-zinc-400">
              <tr>
                <th className="py-3.5 px-5 font-semibold">Warehouse Code</th>
                <th className="py-3.5 px-5 font-semibold">Name</th>
                <th className="py-3.5 px-5 font-semibold">Type</th>
                <th className="py-3.5 px-5 font-semibold">Status</th>
                <th className="py-3.5 px-5 font-semibold">Remarks</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {warehouses.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-12 text-center text-zinc-500">
                    No warehouses configured.
                  </td>
                </tr>
              ) : (
                warehouses.map((w) => (
                  <tr key={w.id} className="hover:bg-white/[0.02] transition-colors">
                    <td className="py-4 px-5 font-bold text-lime-400">
                      {w.warehouse_code}
                    </td>
                    <td className="py-4 px-5 font-medium text-white">
                      {w.warehouse_name}
                    </td>
                    <td className="py-4 px-5">
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-semibold bg-white/5 text-zinc-300 border border-white/10">
                        {w.warehouse_type === "RAW_MATERIAL" ? "Raw Material" : "Finished Goods"}
                      </span>
                    </td>
                    <td className="py-4 px-5">
                      {w.is_active ? (
                        <span className="inline-flex items-center gap-1 text-xs font-semibold text-lime-400">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Active
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-xs font-semibold text-zinc-500">
                          <XCircle className="h-3.5 w-3.5" />
                          Inactive
                        </span>
                      )}
                    </td>
                    <td className="py-4 px-5 text-zinc-400">
                      {w.remarks || "—"}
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
