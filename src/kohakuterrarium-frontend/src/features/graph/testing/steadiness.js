/** How far the bends of lines go from one drawing to the next, and how free they stand. Pure. */

const distance = (p, q) => Math.max(Math.abs(p.x - q.x), Math.abs(p.y - q.y))
const bendsOf = (points) => points.slice(1, -1)

function toStretch(p, a, b) {
  const [x0, x1] = [Math.min(a.x, b.x), Math.max(a.x, b.x)]
  const [y0, y1] = [Math.min(a.y, b.y), Math.max(a.y, b.y)]
  return distance(p, { x: Math.max(x0, Math.min(x1, p.x)), y: Math.max(y0, Math.min(y1, p.y)) })
}
const toLine = (p, points) => Math.min(...points.slice(1).map((b, i) => toStretch(p, points[i], b)))

/** The largest way a bend of a line goes from `before` to `now`; one that comes or goes counts from the line. */
export function jumpOf(before, now) {
  const [a, b] = [bendsOf(before), bendsOf(now)]
  if (a.length === b.length) return Math.max(0, ...a.map((p, i) => distance(p, b[i])))
  return Math.max(0, ...a.map((p) => toLine(p, now)), ...b.map((p) => toLine(p, before)))
}

const toBox = (p, b) => Math.max(b.x - p.x, p.x - b.x - b.width, b.y - p.y, p.y - b.y - b.height)

/** For every bend of `lines` how far the nearest node is that is no end of its line. */
export function roomOfBends(lines, boxes) {
  const out = []
  for (const { points, ends } of lines.values())
    for (const p of bendsOf(points))
      out.push(
        Math.min(...[...boxes].filter(([id]) => !ends.includes(id)).map(([, b]) => toBox(p, b))),
      )
  return out.filter(Number.isFinite)
}

/**
 * How far from the middle of the free space the stretches between two bends
 * lie, as a share of half that space (0 in the middle, 1 at a node), where
 * there is a node on both sides.
 */
export function offMiddle(lines, boxes) {
  const out = []
  for (const { points } of lines.values())
    for (let i = 1; i < points.length - 2; i++) {
      const [a, b] = [points[i], points[i + 1]]
      const flat = Math.abs(a.y - b.y) < 0.5
      const [at, along, size, start, length] = flat
        ? [a.y, "x", "height", "y", "width"]
        : [a.x, "y", "width", "x", "height"]
      const [lo, hi] = [Math.min(a[along], b[along]), Math.max(a[along], b[along])]
      let [l, r] = [-Infinity, Infinity]
      for (const box of boxes.values()) {
        if (box[along] >= hi || box[along] + box[length] <= lo) continue
        if (box[start] + box[size] <= at) l = Math.max(l, box[start] + box[size])
        else if (box[start] >= at) r = Math.min(r, box[start])
      }
      if (Number.isFinite(r - l)) out.push(Math.abs(at - (l + r) / 2) / ((r - l) / 2))
    }
  return out
}

/** For every stretch between two bends how far the nearest node beside it is, either end of its line included. */
export function roomOfStretches(lines, boxes) {
  const out = []
  for (const { points } of lines.values())
    for (let i = 1; i < points.length - 2; i++) {
      const [a, b] = [points[i], points[i + 1]]
      const beside = (box) => {
        const [p, q] = [
          { x: Math.min(a.x, b.x), y: Math.min(a.y, b.y) },
          { x: Math.max(a.x, b.x), y: Math.max(a.y, b.y) },
        ]
        return Math.max(box.x - q.x, p.x - box.x - box.width, box.y - q.y, p.y - box.y - box.height)
      }
      out.push(Math.min(...[...boxes.values()].map(beside)))
    }
  return out
}
