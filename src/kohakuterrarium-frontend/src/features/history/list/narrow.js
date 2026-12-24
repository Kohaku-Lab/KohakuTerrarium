/** The choices that narrow the History list beside its search: a month and a creature. Pure functions. */

import { dateText } from "@/platform/time/dateText"

const pad = (n) => String(n).padStart(2, "0")

/** The months from the one of `oldest` to now, the latest first: `[{ value: "2026-02", label }]`. */
export function monthsSince(oldest, now = new Date()) {
  const first = new Date(oldest || NaN)
  if (Number.isNaN(first.getTime())) return []
  const months = []
  const end = first.getFullYear() * 12 + first.getMonth()
  for (let at = now.getFullYear() * 12 + now.getMonth(); at >= end; at--) {
    const [year, month] = [Math.floor(at / 12), at % 12]
    const label = dateText(new Date(year, month, 1), { month: "long", year: "numeric" })
    months.push({ value: `${year}-${pad(month + 1)}`, label })
  }
  return months
}

/** The first moment of a month as `monthsSince` names it, and that of the next one. */
export function rangeOf(month) {
  const [year, number] = month.split("-").map(Number)
  const start = (at) => new Date(year, at, 1).toISOString()
  return { after: start(number - 1), before: start(number) }
}
