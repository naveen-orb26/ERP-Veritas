"use client"

import { useCallback, useEffect, useMemo, useState } from "react"

import { authenticatedBrowserFetch } from "@/lib/api/browser-client"
import { extractErrorMessage } from "@/lib/api/invoicing-client"

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL || ""

// Mirrors production/materials.py (material_rows, issue_suggestion, issued_lots).
interface MaterialLine {
  id: number
  material_code: string
  material_name: string
  unit: string
  stock_unit: string
  recipe_quantity: string | null
  required_quantity: string
  change_from_recipe_percent: string | null
  from_store: string | null
  issued_quantity: string
  to_issue: string
  available_in_store: string
  covered: string
  short: string
  minimum_stock: string
  moq: string
  unit_error: string
}

interface IssuedLot {
  job_card_material: number
  material_name: string
  stock_unit: string
  warehouse: number
  warehouse_code: string
  material_source: number
  sm_code: string
  quantity: string
}

interface MaterialsResponse {
  job_card: string
  status: string
  active: boolean
  lines: MaterialLine[]
  issued_lots: IssuedLot[]
}

interface SuggestionLot {
  warehouse: number
  warehouse_code: string
  material_source: number
  sm_code: string
  vendor_name: string
  available: string
  suggested: string
}

interface SuggestionLine {
  id: number
  material_name: string
  stock_unit: string
  to_issue: string
  uncovered: string
  lots: SuggestionLot[]
}

interface ScalePreview {
  percent: string
  lines: { id: number; material_name: string; unit: string; from: string; to: string }[]
}

const num = (value: string | null | undefined) => (value == null || value === "" ? 0 : Number(value))
const fmt = (value: string | number | null | undefined, digits = 4) => {
  if (value == null || value === "") return "—"
  const n = Number(value)
  return Number.isFinite(n) ? n.toLocaleString(undefined, { maximumFractionDigits: digits }) : String(value)
}

const inputClass =
  "w-full rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-sm text-white focus:border-lime-400/60 focus:outline-none"

async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await authenticatedBrowserFetch(`${API_BASE_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(extractErrorMessage(data) || "Request failed.")
  return data as T
}

export default function MaterialsCard({ jobCardId }: { jobCardId: number | string }) {
  const [data, setData] = useState<MaterialsResponse | null>(null)
  const [loadError, setLoadError] = useState("")
  const [panel, setPanel] = useState<"" | "adjust" | "issue" | "return">("")
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null)

  const load = useCallback(async () => {
    try {
      const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/production/${jobCardId}/materials/`, {
        cache: "no-store",
      })
      const body = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(extractErrorMessage(body) || "Could not load materials.")
      setData(body)
      setLoadError("")
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "Could not load materials.")
    }
  }, [jobCardId])

  useEffect(() => {
    const timer = setTimeout(load, 0)
    return () => clearTimeout(timer)
  }, [load])

  const done = (text: string) => {
    setNotice({ ok: true, text })
    setPanel("")
    load()
  }

  const shortLines = data?.lines.filter((line) => num(line.short) > 0) ?? []

  return (
    <section className="mt-6 rounded-2xl border border-white/10 bg-white/[0.03] p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold">Raw materials</h2>
          <p className="text-sm text-zinc-400">
            Copied from the recipe. Change one material and the rest follow in proportion; issue from store as work starts.
          </p>
        </div>
        {data?.active && data.lines.length > 0 && (
          <div className="flex gap-2">
            {(["adjust", "issue", "return"] as const).map((name) => (
              <button
                key={name}
                type="button"
                onClick={() => {
                  setNotice(null)
                  setPanel(panel === name ? "" : name)
                }}
                disabled={name === "return" && !data.issued_lots.length}
                className={`rounded-lg px-3 py-2 text-sm disabled:opacity-40 ${panel === name ? "bg-lime-500 font-semibold text-black" : "border border-white/10 text-zinc-200 hover:bg-white/5"}`}
              >
                {name === "adjust" ? "Adjust quantities" : name === "issue" ? "Issue from store" : "Return to store"}
              </button>
            ))}
          </div>
        )}
      </div>

      {loadError && <p className="mt-4 text-sm text-rose-300">{loadError}</p>}
      {notice && <p className={`mt-4 text-sm ${notice.ok ? "text-lime-300" : "text-rose-300"}`}>{notice.text}</p>}
      {data && !data.active && (
        <p className="mt-4 text-sm text-zinc-500">This job card is {data.status.toLowerCase().replace("_", " ")}; materials are closed.</p>
      )}

      {data && data.lines.length === 0 && (
        <p className="mt-4 text-sm text-amber-300">
          No materials: the product has no development sample recipe. Add the recipe to the product&apos;s sample, then create the job card.
        </p>
      )}

      {shortLines.length > 0 && (
        <div className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
          Shortage:{" "}
          {shortLines.map((line) => `${line.material_name} short by ${fmt(line.short)} ${line.stock_unit}`).join("; ")}.
          Reorder from purchasing; the alert closes when stock comes in.
        </div>
      )}

      {data && data.lines.length > 0 && (
        <div className="mt-4 overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="text-left text-xs uppercase tracking-wide text-zinc-500">
              <tr>
                <th className="py-2 pr-4">Material</th>
                <th className="py-2 pr-4">Recipe</th>
                <th className="py-2 pr-4">Required</th>
                <th className="py-2 pr-4">From store</th>
                <th className="py-2 pr-4">Issued</th>
                <th className="py-2 pr-4">To issue</th>
                <th className="py-2 pr-4">In store</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/5">
              {data.lines.map((line) => (
                <tr key={line.id}>
                  <td className="py-2 pr-4">
                    <div className="text-zinc-100">{line.material_name}</div>
                    <div className="text-xs text-zinc-500">{line.material_code}</div>
                  </td>
                  <td className="py-2 pr-4 text-zinc-400">{fmt(line.recipe_quantity)} {line.unit}</td>
                  <td className="py-2 pr-4">
                    {fmt(line.required_quantity)} {line.unit}
                    {line.change_from_recipe_percent && num(line.change_from_recipe_percent) !== 0 && (
                      <span className="ml-1 text-xs text-sky-300">
                        ({num(line.change_from_recipe_percent) > 0 ? "+" : ""}
                        {fmt(line.change_from_recipe_percent, 2)}%)
                      </span>
                    )}
                  </td>
                  <td className="py-2 pr-4 font-medium">
                    {line.unit_error ? <span className="text-xs text-rose-300">{line.unit_error}</span> : `${fmt(line.from_store)} ${line.stock_unit}`}
                  </td>
                  <td className="py-2 pr-4">{fmt(line.issued_quantity)} {line.stock_unit}</td>
                  <td className="py-2 pr-4">{fmt(line.to_issue)} {line.stock_unit}</td>
                  <td className="py-2 pr-4">
                    {fmt(line.available_in_store)} {line.stock_unit}
                    {num(line.available_in_store) <= num(line.minimum_stock) && (
                      <div className="text-xs text-amber-300">at/below minimum {fmt(line.minimum_stock)}</div>
                    )}
                  </td>
                  <td className="py-2">
                    {num(line.short) > 0 ? (
                      <span className="rounded-full bg-rose-500/15 px-2 py-0.5 text-xs text-rose-300">Short {fmt(line.short)}</span>
                    ) : num(line.to_issue) === 0 ? (
                      <span className="rounded-full bg-lime-500/15 px-2 py-0.5 text-xs text-lime-300">Issued</span>
                    ) : (
                      <span className="rounded-full bg-sky-500/15 px-2 py-0.5 text-xs text-sky-300">In stock</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {data && panel === "adjust" && <AdjustPanel jobCardId={jobCardId} lines={data.lines} onDone={done} />}
      {data && panel === "issue" && <IssuePanel jobCardId={jobCardId} onDone={done} />}
      {data && panel === "return" && <ReturnPanel jobCardId={jobCardId} lots={data.issued_lots} onDone={done} />}
    </section>
  )
}

function AdjustPanel({
  jobCardId,
  lines,
  onDone,
}: {
  jobCardId: number | string
  lines: MaterialLine[]
  onDone: (text: string) => void
}) {
  const [anchorId, setAnchorId] = useState<number>(lines[0]?.id)
  const [quantity, setQuantity] = useState("")
  const [percent, setPercent] = useState("")
  const [mode, setMode] = useState<"quantity" | "percent">("quantity")
  const [preview, setPreview] = useState<ScalePreview | null>(null)
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  const anchor = useMemo(() => lines.find((line) => line.id === anchorId), [lines, anchorId])
  const base = num(anchor?.required_quantity)

  // Typing a quantity fills the percent, and the other way round.
  const onQuantity = (value: string) => {
    setMode("quantity")
    setQuantity(value)
    const n = Number(value)
    setPercent(value === "" || !base || !Number.isFinite(n) ? "" : String(Number(((n / base) * 100).toFixed(4))))
  }
  const onPercent = (value: string) => {
    setMode("percent")
    setPercent(value)
    const n = Number(value)
    setQuantity(value === "" || !Number.isFinite(n) ? "" : String(Number(((base * n) / 100).toFixed(4))))
  }

  const value = mode === "quantity" ? quantity : percent

  useEffect(() => {
    if (!anchorId || value === "" || !Number.isFinite(Number(value))) {
      const clear = setTimeout(() => setPreview(null), 0)
      return () => clearTimeout(clear)
    }
    const timer = setTimeout(async () => {
      try {
        const result = await post<ScalePreview>(`/api/production/${jobCardId}/scale-materials/`, {
          anchor: anchorId,
          mode,
          value,
          preview: true,
        })
        setPreview(result)
        setError("")
      } catch (err) {
        setPreview(null)
        setError(err instanceof Error ? err.message : "Preview failed.")
      }
    }, 300)
    return () => clearTimeout(timer)
  }, [anchorId, mode, value, jobCardId])

  async function save() {
    setBusy(true)
    try {
      const result = await post<ScalePreview>(`/api/production/${jobCardId}/scale-materials/`, {
        anchor: anchorId,
        mode,
        value,
      })
      onDone(`Materials scaled by ${result.percent}%.`)
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-6 space-y-4 rounded-xl border border-white/10 p-4">
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="space-y-1">
          <span className="text-xs text-zinc-400">Material to change</span>
          <select
            className={inputClass}
            value={anchorId}
            onChange={(event) => {
              setAnchorId(Number(event.target.value))
              setQuantity("")
              setPercent("")
            }}
          >
            {lines.map((line) => (
              <option key={line.id} value={line.id}>
                {line.material_name} ({fmt(line.required_quantity)} {line.unit})
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className="text-xs text-zinc-400">Change by quantity (+/−, {anchor?.unit})</span>
          <input className={inputClass} type="number" step="any" value={quantity} onChange={(e) => onQuantity(e.target.value)} placeholder="e.g. 2.5 or -1" />
        </label>
        <label className="space-y-1">
          <span className="text-xs text-zinc-400">or by percent (+/−)</span>
          <input className={inputClass} type="number" step="any" value={percent} onChange={(e) => onPercent(e.target.value)} placeholder="e.g. 10 or -5" />
        </label>
      </div>

      {preview && (
        <div className="overflow-x-auto">
          <p className="mb-2 text-xs text-zinc-400">Every material changes by {preview.percent}%:</p>
          <table className="min-w-full text-sm">
            <tbody className="divide-y divide-white/5">
              {preview.lines.map((line) => (
                <tr key={line.id}>
                  <td className="py-1 pr-4 text-zinc-300">{line.material_name}</td>
                  <td className="py-1 pr-4 text-zinc-500">{fmt(line.from)} {line.unit}</td>
                  <td className="py-1 pr-4">→</td>
                  <td className="py-1 font-medium text-white">{fmt(line.to)} {line.unit}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {error && <p className="text-sm text-rose-300">{error}</p>}
      <div className="flex justify-end">
        <button
          type="button"
          disabled={!preview || busy}
          onClick={save}
          className="rounded-lg bg-lime-500 px-4 py-2 text-sm font-semibold text-black disabled:opacity-50"
        >
          {busy ? "Saving…" : "Save new quantities"}
        </button>
      </div>
    </div>
  )
}

function IssuePanel({ jobCardId, onDone }: { jobCardId: number | string; onDone: (text: string) => void }) {
  const [lines, setLines] = useState<SuggestionLine[] | null>(null)
  const [amounts, setAmounts] = useState<Record<string, string>>({})
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const response = await authenticatedBrowserFetch(`${API_BASE_URL}/api/production/${jobCardId}/issue-suggestion/`, {
          cache: "no-store",
        })
        const body: SuggestionLine[] = await response.json()
        if (cancelled) return
        setLines(body)
        const initial: Record<string, string> = {}
        for (const line of body)
          for (const lot of line.lots) initial[`${line.id}:${lot.warehouse}:${lot.material_source}`] = num(lot.suggested) ? lot.suggested : ""
        setAmounts(initial)
      } catch {
        if (!cancelled) setError("Could not load store stock.")
      }
    })()
    return () => {
      cancelled = true
    }
  }, [jobCardId])

  async function issue() {
    if (!lines) return
    const payload = lines
      .map((line) => ({
        job_card_material: line.id,
        allocations: line.lots
          .map((lot) => ({
            warehouse: lot.warehouse,
            material_source: lot.material_source,
            quantity: amounts[`${line.id}:${lot.warehouse}:${lot.material_source}`] || "0",
          }))
          .filter((allocation) => num(allocation.quantity) > 0),
      }))
      .filter((line) => line.allocations.length > 0)
    setBusy(true)
    try {
      await post(`/api/production/${jobCardId}/issue-materials/`, { lines: payload })
      onDone("Materials issued from store.")
    } catch (err) {
      setError(err instanceof Error ? err.message : "Issue failed.")
    } finally {
      setBusy(false)
    }
  }

  if (!lines) return <p className="mt-6 text-sm text-zinc-400">{error || "Loading store stock…"}</p>

  return (
    <div className="mt-6 space-y-4 rounded-xl border border-white/10 p-4">
      <p className="text-xs text-zinc-400">Oldest stock is suggested first. Change the split if you take from a different vendor or store.</p>
      {lines.map((line) => (
        <div key={line.id}>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <span className="font-medium">{line.material_name}</span>
            <span className="text-xs text-zinc-400">
              To issue {fmt(line.to_issue)} {line.stock_unit}
              {num(line.uncovered) > 0 && (
                <span className="ml-2 text-rose-300">store short by {fmt(line.uncovered)} {line.stock_unit}</span>
              )}
            </span>
          </div>
          {num(line.to_issue) === 0 ? (
            <p className="text-xs text-zinc-500">Fully issued.</p>
          ) : line.lots.length === 0 ? (
            <p className="text-xs text-rose-300">No stock in any store.</p>
          ) : (
            <table className="mt-1 min-w-full text-sm">
              <tbody className="divide-y divide-white/5">
                {line.lots.map((lot) => {
                  const key = `${line.id}:${lot.warehouse}:${lot.material_source}`
                  return (
                    <tr key={key}>
                      <td className="py-1 pr-4 text-zinc-300">
                        {lot.sm_code} <span className="text-xs text-zinc-500">({lot.vendor_name}, {lot.warehouse_code})</span>
                      </td>
                      <td className="py-1 pr-4 text-xs text-zinc-500">available {fmt(lot.available)} {line.stock_unit}</td>
                      <td className="w-40 py-1">
                        <input
                          className={inputClass}
                          type="number"
                          min="0"
                          step="any"
                          max={lot.available}
                          value={amounts[key] ?? ""}
                          onChange={(event) => setAmounts({ ...amounts, [key]: event.target.value })}
                        />
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
        </div>
      ))}
      {error && <p className="text-sm text-rose-300">{error}</p>}
      <div className="flex justify-end">
        <button type="button" disabled={busy} onClick={issue} className="rounded-lg bg-lime-500 px-4 py-2 text-sm font-semibold text-black disabled:opacity-50">
          {busy ? "Issuing…" : "Issue from store"}
        </button>
      </div>
    </div>
  )
}

function ReturnPanel({
  jobCardId,
  lots,
  onDone,
}: {
  jobCardId: number | string
  lots: IssuedLot[]
  onDone: (text: string) => void
}) {
  const [amounts, setAmounts] = useState<Record<string, string>>({})
  const [error, setError] = useState("")
  const [busy, setBusy] = useState(false)

  async function submit() {
    const payload = lots
      .map((lot) => ({
        job_card_material: lot.job_card_material,
        warehouse: lot.warehouse,
        material_source: lot.material_source,
        quantity: amounts[`${lot.job_card_material}:${lot.warehouse}:${lot.material_source}`] || "0",
      }))
      .filter((line) => num(line.quantity) > 0)
    setBusy(true)
    try {
      await post(`/api/production/${jobCardId}/return-materials/`, { lines: payload })
      onDone("Unused material returned to store.")
    } catch (err) {
      setError(err instanceof Error ? err.message : "Return failed.")
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-6 space-y-3 rounded-xl border border-white/10 p-4">
      <p className="text-xs text-zinc-400">Unused material goes back to the store and vendor lot it was issued from.</p>
      <table className="min-w-full text-sm">
        <tbody className="divide-y divide-white/5">
          {lots.map((lot) => {
            const key = `${lot.job_card_material}:${lot.warehouse}:${lot.material_source}`
            return (
              <tr key={key}>
                <td className="py-1 pr-4 text-zinc-300">
                  {lot.material_name} <span className="text-xs text-zinc-500">({lot.sm_code}, {lot.warehouse_code})</span>
                </td>
                <td className="py-1 pr-4 text-xs text-zinc-500">issued {fmt(lot.quantity)} {lot.stock_unit}</td>
                <td className="w-40 py-1">
                  <input
                    className={inputClass}
                    type="number"
                    min="0"
                    step="any"
                    max={lot.quantity}
                    value={amounts[key] ?? ""}
                    onChange={(event) => setAmounts({ ...amounts, [key]: event.target.value })}
                  />
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      {error && <p className="text-sm text-rose-300">{error}</p>}
      <div className="flex justify-end">
        <button type="button" disabled={busy} onClick={submit} className="rounded-lg bg-lime-500 px-4 py-2 text-sm font-semibold text-black disabled:opacity-50">
          {busy ? "Returning…" : "Return to store"}
        </button>
      </div>
    </div>
  )
}
