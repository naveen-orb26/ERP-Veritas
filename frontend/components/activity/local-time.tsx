"use client"

// Renders a timestamp in the viewer's own time zone.
export function LocalTime({ iso }: { iso: string }) {
  const date = new Date(iso)
  return (
    <time dateTime={iso} suppressHydrationWarning>
      {date.toLocaleString(undefined, {
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      })}
    </time>
  )
}
