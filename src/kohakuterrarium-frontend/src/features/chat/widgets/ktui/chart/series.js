/** What a chart draws: its named series with their colours, and what is folded into "others". */

import { SERIES_TOKENS } from "@/features/markdown/code/gemTokens.js"

import { toDisplay } from "@/features/chat/widgets/ktui/live/expr.js"
import { finite, splitUnit } from "./scale.js"

export const MAX_COLORS = SERIES_TOKENS.length
export const OTHERS_COLOR = "var(--kg-mark-off)"

/** A value as a creature may write it: a template gives "3" where 3 is meant. */
function value(v) {
  if (Array.isArray(v)) return v.map(value)
  return typeof v === "string" && /^-?\d+(?:\.\d+)?$/.test(v.trim()) ? Number(v) : v
}

/** The colour of series `i`: the four gems in their order, then the quiet grey of "others". */
export function seriesColor(i) {
  return i < MAX_COLORS ? `var(--kg-${SERIES_TOKENS[i]})` : OTHERS_COLOR
}

/**
 * The numeric series of a chart. With more than four, the first keeps its colour and
 * the others are drawn quiet (`quiet: true`). Returns `{series, unit}`; a unit that the
 * title or every name carries in brackets is taken out of the names.
 */
export function readSeries(raw, title, unnamed) {
  const labels = raw.map((s, i) => String(toDisplay(s?.name) || unnamed(i + 1)))
  const split = labels.map(splitUnit)
  const shared = split.length && split.every((s) => s.unit && s.unit === split[0].unit)
  const unit = shared ? split[0].unit : splitUnit(title).unit
  const many = raw.length > MAX_COLORS
  const series = raw.map((s, i) => ({
    key: i,
    name: shared ? split[i].name : labels[i],
    data: Array.isArray(s?.data) ? s.data.map(value) : [],
    quiet: many && i > 0,
    color: many && i > 0 ? OTHERS_COLOR : seriesColor(i),
  }))
  return { series, unit }
}

/** Numbers of one series; anything that is no number is a gap (`null`). */
export const numbers = (data) => data.map((v) => (finite(v) ? v : null))

/** Stacked series: from the fifth on they are one, since a sum of parts must stay whole. */
export function foldStack(series, othersName) {
  if (series.length <= MAX_COLORS) return series
  const rest = series.slice(MAX_COLORS)
  const length = Math.max(...rest.map((s) => s.data.length))
  const sum = (i) =>
    rest.reduce((total, s) => (finite(s.data[i]) ? (total ?? 0) + s.data[i] : total), null)
  const kept = series
    .slice(0, MAX_COLORS)
    .map((s, i) => ({ ...s, quiet: false, color: seriesColor(i) }))
  const data = Array.from({ length }, (_, i) => sum(i))
  return [
    ...kept,
    { key: MAX_COLORS, name: othersName(rest.length), data, quiet: false, color: OTHERS_COLOR },
  ]
}

/** Each stacked segment as `[from, to]`: positive values pile up from zero, negative ones down. */
export function stackSegments(series, count) {
  const up = new Array(count).fill(0)
  const down = new Array(count).fill(0)
  return series.map((s) =>
    Array.from({ length: count }, (_, i) => {
      const v = s.data[i]
      if (!finite(v) || v === 0) return null
      const total = v > 0 ? up : down
      const from = total[i]
      total[i] += v
      return [from, total[i]]
    }),
  )
}
