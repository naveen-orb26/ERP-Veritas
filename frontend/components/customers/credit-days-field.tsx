"use client"

/** Credit days drive invoice due dates and payment reminders (backend: Customer.credit_days). */
export function creditDaysPayload(value: string): number | null {
  return value.trim() === "" ? null : Number(value)
}

export default function CreditDaysField({
  value,
  onChange,
  error,
}: {
  value: string
  onChange: (value: string) => void
  error?: string
}) {
  return (
    <div>
      <label className="mb-2 block">Credit Days</label>
      <input
        type="number"
        min={0}
        step={1}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder="e.g. 45 (0 = advance)"
        className="w-full rounded-lg border border-zinc-700 bg-zinc-900 px-4 py-3"
      />
      <p className="mt-1 text-xs text-zinc-500">
        Payment is due this many days after the Tally invoice date. Leave empty if not agreed: no due date or reminders.
      </p>
      {error && <p className="mt-1 text-sm text-red-400">{error}</p>}
    </div>
  )
}
