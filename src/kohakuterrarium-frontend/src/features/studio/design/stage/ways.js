/** The lines of a stage: right-angled, with round corners; those that start at one place share their way. */

const ROUND = 12
const HEAD = 7
const START = 5

/** Whether the columns of the stage `el` stand under each other, as design.css says. */
export const isStacked = (el) =>
  getComputedStyle(el).getPropertyValue("--st-stacked").trim() === "1"

/** From `[x, y]` to `[u, v]`, leaving and arriving sideways, or from above when not `sideways`. */
export function way([x, y], [u, v], sideways) {
  if (!sideways) {
    if (Math.abs(u - x) < 2) return `M${x} ${y}V${v}`
    const m = Math.round((y + v) / 2)
    const s = Math.sign(u - x)
    const q = Math.min(ROUND, Math.abs(u - x) / 2, Math.abs(v - y) / 2)
    return `M${x} ${y}V${m - q}Q${x} ${m} ${x + s * q} ${m}H${u - s * q}Q${u} ${m} ${u} ${m + q}V${v}`
  }
  if (Math.abs(v - y) < 2) return `M${x} ${y}H${u}`
  const m = Math.round((x + u) / 2)
  const s = Math.sign(v - y)
  const q = Math.min(ROUND, Math.abs(v - y) / 2)
  return `M${x} ${y}H${m - q}Q${m} ${y} ${m} ${y + s * q}V${v - s * q}Q${m} ${v} ${m + q} ${v}H${u}`
}

/** One line as `{ id, on, path, dot, head }`, to be drawn with a dot at `from` and an arrow at `to`. */
export function line({ id, from, to, sideways = true, on = false }) {
  const [u, v] = to
  const end = sideways ? [u - HEAD, v] : [u, v - HEAD]
  const start = sideways ? [from[0] + START, from[1]] : [from[0], from[1] + START]
  const head = `M${u} ${v}l${sideways ? "-9 -5v10z" : "-5 -9h10z"}`
  return { id, on, path: way(start, end, sideways), dot: start, head }
}

/**
 * The lines from the boxes `ins` to `it` and from there to `outs`, each `{ id, on, l, r, t, b, x, y }`.
 * Under each other (`stacked`) one line leads in and one out.
 */
export function throughLines({ ins, it, outs, stacked, gap = 28 }) {
  if (!it) return []
  if (stacked) {
    const [last, first] = [ins.at(-1), outs[0]]
    const lines = []
    if (last)
      lines.push({
        id: last.id,
        on: ins.some((one) => one.on),
        from: [it.x, last.b],
        to: [it.x, it.t - 2],
      })
    if (first)
      lines.push({
        id: first.id,
        on: outs.some((one) => one.on),
        from: [it.x, it.b + 2],
        to: [it.x, first.t - gap],
      })
    return lines.map((one) => line({ ...one, sideways: false }))
  }
  const middle = (boxes) => Math.round((boxes[0].y + boxes.at(-1).y) / 2)
  return [
    ...ins.map((one) => line({ ...one, from: [one.r, one.y], to: [it.l - 4, middle(ins)] })),
    ...outs.map((one) => line({ ...one, from: [it.r + 4, middle(outs)], to: [one.l - 1, one.y] })),
  ]
}

/** The lines of a turn from stop to stop, and from `it` down to those where it acts (`here`). */
export function courseLines({ it, stops, stacked }) {
  if (!it || stacked) return []
  const along = stops
    .slice(1)
    .map((one, at) =>
      line({ id: `to-${one.id}`, from: [stops[at].r, stops[at].y], to: [one.l - 1, one.y] }),
    )
  const down = stops
    .filter((one) => one.here)
    .map((one) =>
      line({
        id: one.id,
        on: one.on,
        from: [it.x, it.b + 3],
        to: [one.x, one.t - 4],
        sideways: false,
      }),
    )
  return [...along, ...down]
}
