/**
 * What one right-angled stretch of a way costs among the nodes, titles and
 * lines around it. Pure.
 */

/** Too near a node: for the stretch at a port, which stays where it is, and for one between two bends (see `setFree`). */
const NEXT_TO = 14
const NEXT_TO_INNER = 7
/** Two lines this near read as one. */
const AS_ONE = 5
const BESIDE = 5
export const INSIDE = 3
export const HIT = 100000
const CLOSE = 600
const TOUCHING = 3000
const CROSSING = 160
/** To lie on another line, which is set apart from it afterwards. */
const SHARED = 160
const ALONG_FRAME = 20
export const TOGETHER = 0.95
const OVER_TITLE = 12000
/** A free space narrower than `ROOMY` between two nodes costs `NARROW` for each px it lacks. */
const ROOMY = 60
const NARROW = 1

export const near = (a, b) => Math.abs(a - b) < 0.5

/** How far two spans run along each other. */
export const shared = (a, b) => Math.max(0, Math.min(a.hi, b.hi) - Math.max(a.lo, b.lo))

/** How many of the ascending `values` lie below `v`, those equal to it counted with `same`. */
function below(values, v, same = false) {
  let [lo, hi] = [0, values.length]
  while (lo < hi) {
    const mid = (lo + hi) >> 1
    if (values[mid] < v || (same && values[mid] === v)) lo = mid + 1
    else hi = mid
  }
  return lo
}

/**
 * What stretches in rows (`flat`) or in columns meet. `walls` are the boxes as
 * `{start, end}` across such stretches and `{lo, hi}` along them, `alongs` the
 * lanes that run like them and `crossed` those that run across. What lies near
 * one row or column is looked up once.
 */
function sideOf(walls, alongs, crossed) {
  const nodes = walls.filter((w) => !w.title)
  const byEnd = [...nodes].sort((a, b) => a.end - b.end)
  const byStart = [...nodes].sort((a, b) => a.start - b.start)
  const [ends, starts] = [byEnd.map((w) => w.end), byStart.map((w) => w.start)]
  const known = new Map()
  const lookUp = (at) => ({
    beside: walls.filter((w) => at > w.start - NEXT_TO && at < w.end + NEXT_TO),
    alongs: alongs.filter((o) => Math.abs(at - o.at) < AS_ONE),
    crossed: crossed
      .filter((o) => at > o.lo + 0.5 && at < o.hi - 0.5)
      .map((o) => o.at)
      .sort((a, b) => a - b),
    before: below(ends, at, true) - 1,
    after: below(starts, at),
  })
  return {
    at(at) {
      if (!known.has(at)) known.set(at, lookUp(at))
      return known.get(at)
    },
    /** How wide the space between the nodes on both sides of a stretch is. */
    space({ before, after }, { lo, hi }) {
      const along = (w) => hi > w.lo && lo < w.hi
      while (before >= 0 && !along(byEnd[before])) before--
      while (after < byStart.length && !along(byStart[after])) after++
      return before < 0 || after === byStart.length
        ? Infinity
        : byStart[after].start - byEnd[before].end
    },
  }
}

/**
 * `(lane, end)` → cost of one stretch of a way from `from` to `to`, the first
 * or last one (`end`) or not. What runs along the `bundle` counts for little of
 * its length, and a narrow space between two nodes costs more than a wide one.
 */
export function stretchCost(from, to, boxes, { joined, apart, frames }, bundle) {
  const own = (b) =>
    [from.x, to.x].some((x) => near(x, b.x) || near(x, b.x + b.width)) &&
    [from.y, to.y].some((y) => y > b.y && y < b.y + b.height)
  const rows = boxes.map((b) => ({
    start: b.y,
    end: b.y + b.height,
    lo: b.x,
    hi: b.x + b.width,
    title: b.title,
    mine: own(b),
  }))
  const columns = rows.map((w) => ({ ...w, start: w.lo, end: w.hi, lo: w.start, hi: w.end }))
  const lines = [...joined, ...apart]
  const alongs = [
    ...apart.map((l) => ({ ...l, weight: (run) => (run > 1 ? SHARED : 0) })),
    ...frames.map((l) => ({ ...l, weight: (run) => run * ALONG_FRAME })),
  ]
  const flat = (l) => l.flat
  const upright = (l) => !l.flat
  const inRows = sideOf(rows, alongs.filter(flat), lines.filter(upright))
  const inColumns = sideOf(columns, alongs.filter(upright), lines.filter(flat))

  return (l, end = false) => {
    const side = l.flat ? inRows : inColumns
    const there = side.at(l.at)
    let cost = l.hi - l.lo - TOGETHER * bundle.along(l)
    const nears = (w, gap) =>
      l.hi > w.lo - gap && l.lo < w.hi + gap && l.at > w.start - gap && l.at < w.end + gap
    for (const w of there.beside) {
      if (!nears(w, end ? NEXT_TO : NEXT_TO_INNER)) continue
      if (nears(w, -INSIDE)) cost += w.title ? OVER_TITLE : HIT
      else if (!w.title && !(w.mine && end)) cost += nears(w, BESIDE) ? TOUCHING : CLOSE
    }
    if (!end) cost += NARROW * Math.max(0, ROOMY - side.space(there, l))
    const crossed = below(there.crossed, l.hi - 0.5) - below(there.crossed, l.lo + 0.5, true)
    if (crossed > 0) cost += CROSSING * crossed
    for (const o of there.alongs) cost += o.weight(shared(l, o))
    return cost
  }
}
