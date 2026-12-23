/** Shapes of a chart as SVG paths, and where its labels fit. */

const RADIUS = 4

const r2 = (n) => Math.round(n * 100) / 100

/**
 * A bar from `from` to `to` along the value axis, `size` thick from `at` on. Its end at `to`
 * is rounded when `round` is set. `flat` bars run along x.
 */
export function barPath({ at, size, from, to, round = true, flat = false }) {
  const length = Math.abs(to - from)
  const r = round ? r2(Math.min(RADIUS, size / 2, length)) : 0
  const sign = to >= from ? 1 : -1
  const [a, b, f, t, inner] = [at, at + size, from, to, to - sign * r].map(r2)
  const p = (across, along) => (flat ? `${along},${across}` : `${across},${along}`)
  if (!r) return `M${p(a, f)}L${p(a, t)}L${p(b, t)}L${p(b, f)}Z`
  return `M${p(a, f)}L${p(a, inner)}Q${p(a, t)} ${p(r2(at + r), t)}L${p(r2(at + size - r), t)}Q${p(b, t)} ${p(b, inner)}L${p(b, f)}Z`
}

/** Runs of neighbouring points; a gap (`null`) ends one. */
export function runs(points) {
  const out = [[]]
  for (const p of points) {
    if (p) out[out.length - 1].push(p)
    else if (out[out.length - 1].length) out.push([])
  }
  return out.filter((run) => run.length)
}

const line = (run) => run.map(([x, y]) => `${r2(x)},${r2(y)}`).join("L")

export const linePath = (points) =>
  runs(points)
    .filter((run) => run.length > 1)
    .map((run) => `M${line(run)}`)
    .join("")

export const areaPath = (points, base) =>
  runs(points)
    .filter((run) => run.length > 1)
    .map(
      (run) =>
        `M${r2(run[0][0])},${r2(base)}L${line(run)}L${r2(run[run.length - 1][0])},${r2(base)}Z`,
    )
    .join("")

/** Points with no neighbour to draw a line to. */
export const lonePoints = (points) =>
  runs(points)
    .filter((run) => run.length === 1)
    .map((run) => run[0])

/** A pie slice around `[cx, cy]` between two shares of the full circle, from twelve o'clock. */
export function slicePath(cx, cy, r, from, to) {
  if (to - from >= 1 - 1e-9)
    return `M${cx - r},${cy}a${r},${r} 0 1,0 ${2 * r},0a${r},${r} 0 1,0 ${-2 * r},0`
  const at = (share) => {
    const angle = share * Math.PI * 2 - Math.PI / 2
    return `${r2(cx + r * Math.cos(angle))},${r2(cy + r * Math.sin(angle))}`
  }
  return `M${cx},${cy}L${at(from)}A${r},${r} 0 ${to - from > 0.5 ? 1 : 0},1 ${at(to)}Z`
}

/**
 * Heights for labels that belong at `wanted`, at least `gap` apart and inside `low`..`high`,
 * in the given order; null when one would stand further than `reach` from its place.
 */
export function spreadLabels(wanted, { gap, low, high, reach }) {
  const order = wanted.map((y, i) => ({ y, i })).sort((a, b) => a.y - b.y)
  let floor = low
  for (const item of order) {
    item.at = Math.max(item.y, floor)
    floor = item.at + gap
  }
  let ceiling = high
  for (const item of [...order].reverse()) {
    item.at = Math.min(item.at, ceiling)
    ceiling = item.at - gap
  }
  if (order.some((item) => item.at < low || Math.abs(item.at - item.y) > reach)) return null
  const out = []
  for (const item of order) out[item.i] = item.at
  return out
}
