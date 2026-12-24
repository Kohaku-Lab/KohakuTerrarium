/**
 * The way of one line from port to port: right-angled, out of the one port and
 * into the other in the direction of the drawing, around what lies between
 * them, and along the lines it shares a port with. Pure.
 */

export const STUB = 22
export const LANE = 10
const LEAST = 12
const LANES = 4
const CLEAR = 16
const NEXT_TO = 14
const BESIDE = 5
export const INSIDE = 3
const HIT = 100000
const CLOSE = 600
const TOUCHING = 3000
const BEND = 24
const CROSSING = 160
const SHARED = 4
const ALONG_FRAME = 20
const TOGETHER = 0.95
const OVER_TITLE = 12000
const SAME = 1e-6

export const near = (a, b) => Math.abs(a - b) < 0.5

function tidy(points) {
  const out = []
  for (const p of points) {
    const last = out[out.length - 1]
    if (last && near(last.x, p.x) && near(last.y, p.y)) continue
    const before = out[out.length - 2]
    if (
      before &&
      ((near(before.x, last.x) && near(last.x, p.x)) ||
        (near(before.y, last.y) && near(last.y, p.y)))
    )
      out.pop()
    out.push(p)
  }
  return out
}

/** Whether the right-angled stretch `a`-`b` comes nearer than `gap` to the box (negative: goes that far into it). */
export const meets = ([a, b], box, gap) =>
  Math.max(a.x, b.x) > box.x - gap &&
  Math.min(a.x, b.x) < box.x + box.width + gap &&
  Math.max(a.y, b.y) > box.y - gap &&
  Math.min(a.y, b.y) < box.y + box.height + gap

export const segments = (points) => points.slice(1).map((p, i) => [points[i], p])

/** A right-angled stretch as the row or column (`flat` or not) it lies in, `at`, and its span. */
function laneOf([a, b]) {
  const flat = Math.abs(a.y - b.y) <= Math.abs(a.x - b.x)
  const [from, to, at] = flat ? [a.x, b.x, a.y] : [a.y, b.y, a.x]
  return { flat, at, lo: Math.min(from, to), hi: Math.max(from, to) }
}

export const lanesOf = (points) => segments(points).map(laneOf)

/** How far two spans run along each other. */
const shared = (a, b) => Math.max(0, Math.min(a.hi, b.hi) - Math.max(a.lo, b.lo))

/** The same rows and columns with every stretch that several lanes cover taken once. */
export function covered(lanes) {
  const at = new Map()
  for (const l of lanes) {
    const key = `${l.flat}${Math.round(l.at)}`
    if (!at.has(key)) at.set(key, [])
    at.get(key).push(l)
  }
  const out = []
  for (const row of at.values()) {
    let last = null
    for (const l of row.sort((a, b) => a.lo - b.lo)) {
      if (last && l.lo <= last.hi) last.hi = Math.max(last.hi, l.hi)
      else out.push((last = { ...l }))
    }
  }
  return out
}

/** Routes that belong together: the rows and columns they lie in, and how much of a stretch runs along them. */
function bundleOf(lanes) {
  const lying = { row: new Map(), column: new Map() }
  for (const l of lanes) {
    const at = l.flat ? lying.row : lying.column
    if (!at.has(l.at)) at.set(l.at, [])
    at.get(l.at).push(l)
  }
  return {
    columns: [...lying.column.keys()],
    rows: [...lying.row.keys()],
    has: (l) => (l.flat ? lying.row : lying.column).has(l.at),
    along(l) {
      let run = 0
      for (const o of (l.flat ? lying.row : lying.column).get(l.at) || [])
        run = Math.max(run, shared(l, o))
      return run
    },
  }
}

const turn = ({ x, y }) => ({ x: y, y: x })
const turnBox = (b) => ({ ...b, x: b.y, y: b.x, width: b.height, height: b.width })
const turnLane = (l) => ({ ...l, flat: !l.flat })
const NOTHING = Object.freeze({ joined: [], apart: [], frames: [] })

/**
 * Route from `from` to `to`, leaving the one and entering the other in
 * `direction`. `boxes`: every node, the two ends included, and with `title`
 * what a line had better not cover; `lying`: the lanes of what is drawn
 * already. The routes that are `joined` share a port and their kind with
 * this one and had better share its way, those `apart` do not, and
 * `frames` may be crossed. `before`: the route it had.
 */
export function portRoute(from, to, direction, boxes = [], lying = NOTHING, before = null) {
  if (direction !== "down") return routeRight(from, to, boxes, lying, before)
  const turned = Object.fromEntries(
    Object.entries(lying).map(([kind, lanes]) => [kind, lanes.map(turnLane)]),
  )
  const route = routeRight(turn(from), turn(to), boxes.map(turnBox), turned, before?.map(turn))
  return route.map(turn)
}

function routeRight(from, to, boxes, lying, before) {
  const lanes = [...Array(LANES)].map((_, i) => i * LANE)
  const span = to.x - from.x
  const walls = boxes.flatMap((b) => [b.x - CLEAR, b.x + b.width + CLEAR])
  const fits = (x) => x >= from.x + CLEAR && x <= to.x - CLEAR
  const bundle = bundleOf(lying.joined)
  const search = searchOf(from, to, boxes, lying, bundle)
  // The way it had is a good one already: what costs more need not be looked at.
  if (before) search.take(stretched(before, from, to))
  if (span >= 2 * STUB) {
    const turns = new Set([from.x + span / 2, ...walls])
    for (const l of lanes) turns.add(from.x + STUB + l).add(to.x - STUB - l)
    for (const x of turns) if (fits(x)) search.across(x)
  }
  // Two ports that nearly touch: straight across, however little room there is.
  else if (span >= LEAST) search.across(from.x + span / 2)
  for (const x of bundle.columns) if (fits(x)) search.across(x)
  const rows = new Set([(from.y + to.y) / 2, ...bundle.rows])
  for (const b of boxes)
    for (const l of lanes) rows.add(b.y - CLEAR - l).add(b.y + b.height + CLEAR + l)
  const pairs = lanes.map((l) => [from.x + STUB + l, to.x - STUB - l])
  for (const x of bundle.columns) {
    if (x >= from.x + CLEAR) pairs.push([x, to.x - STUB])
    if (x <= to.x - CLEAR) pairs.push([from.x + STUB, x])
  }
  const best = search.around(pairs, rows)
  if (best.score < HIT) return best.points
  // A node lies beside an end: the line first passes it, then turns to the other end.
  const aside = []
  for (const x of walls) {
    if (x <= to.x - CLEAR) aside.push([from.x + STUB, x])
    if (x >= from.x + CLEAR) aside.push([x, to.x - STUB])
  }
  return search.around(aside, rows).points
}

/** A way with its two ends moved to `from` and `to`, or null when it has no turn, or no room before one, to take that up. */
function stretched(points, from, to) {
  const n = points.length
  if (n < 4) return null
  const [first, last] = [points[1], points[n - 2]]
  if (!near(points[0].y, first.y) || !near(last.y, points[n - 1].y)) return null
  if (first.x < from.x + CLEAR || last.x > to.x - CLEAR) return null
  const inner = points.slice(2, n - 2)
  return tidy([from, { x: first.x, y: from.y }, ...inner, { x: last.x, y: to.y }, to])
}

/** A value per pair of numbers, worked out once. */
function memo(work) {
  const known = new Map()
  return (a, b) => {
    if (!known.has(a)) known.set(a, new Map())
    const row = known.get(a)
    if (!row.has(b)) row.set(b, work(a, b))
    return row.get(b)
  }
}

/** The cheapest way found so far, over ways of one turn (`across`) and around by a row (`around`). */
function searchOf(from, to, boxes, lying, bundle) {
  const cost = stretchCost(from, to, boxes, lying, bundle)
  let best = { points: null, score: Infinity, nth: 0 }
  let count = 0
  // Of two ways that cost the same the one named first is taken, so the same drawing has the same lines.
  const wins = (score, nth) =>
    score < best.score - SAME || (score <= best.score + SAME && nth < best.nth)

  function take(points, nth = count++) {
    if (!points) return
    const lanes = lanesOf(points)
    let score = (points.length - 2) * BEND
    lanes.forEach((l, i) => (score += cost(l, i === 0 || i === lanes.length - 1)))
    if (wins(score, nth)) best = { points, score, nth }
  }

  const flat = (at, a, b) => ({ flat: true, at, lo: Math.min(a, b), hi: Math.max(a, b) })
  const upright = (at, a, b) => ({ flat: false, at, lo: Math.min(a, b), hi: Math.max(a, b) })
  const least = (l) => (l.hi - l.lo) * (bundle.has(l) ? 1 - TOGETHER : 1)
  // Many ways share a stretch: what it costs is worked out once.
  const out = memo((x) => cost(flat(from.y, from.x, x), true))
  const into = memo((x) => cost(flat(to.y, x, to.x), true))
  const leaving = memo((x, y) => cost(upright(x, from.y, y)))
  const entering = memo((x, y) => cost(upright(x, y, to.y)))

  /** The best way so far, those over a column of `pairs` ([out at x, in at x]) and a row included. */
  function around(pairs, rows) {
    const open = []
    for (const [x0, x1] of pairs) {
      const ends = near(x0, x1) ? 0 : out(x0) + into(x1) + 4 * BEND
      for (const y of rows) {
        const nth = count++
        const [a, b] = [
          { x: x0, y },
          { x: x1, y },
        ]
        // Where two stretches lie in one line they are one: such a way is taken as a whole.
        if (near(x0, x1) || near(y, from.y) || near(y, to.y)) {
          take(tidy([from, { x: x0, y: from.y }, a, b, { x: x1, y: to.y }, to]), nth)
          continue
        }
        if (ends > best.score + SAME) continue
        const floor =
          ends +
          least(upright(x0, from.y, y)) +
          least(flat(y, x0, x1)) +
          least(upright(x1, y, to.y))
        if (floor <= best.score + SAME) open.push({ a, b, ends, floor, nth })
      }
    }
    // Once the least a way can cost is more than the best, no later one can win.
    for (const { a, b, ends, floor, nth } of open.sort((p, q) => p.floor - q.floor)) {
      if (floor > best.score + SAME) break
      let score = ends + leaving(a.x, a.y)
      if (score <= best.score + SAME) score += entering(b.x, b.y)
      if (score <= best.score + SAME) score += cost(flat(a.y, a.x, b.x))
      if (wins(score, nth)) {
        const points = [from, { x: a.x, y: from.y }, a, b, { x: b.x, y: to.y }, to]
        best = { points, score, nth }
      }
    }
    return best
  }

  return {
    take,
    across: (x) => take(tidy([from, { x, y: from.y }, { x, y: to.y }, to])),
    around,
  }
}

/** Whether a lane comes nearer than `gap` to the box (see `meets`). */
const nears = ({ flat, at, lo, hi }, b, gap) =>
  flat
    ? hi > b.x - gap && lo < b.x + b.width + gap && at > b.y - gap && at < b.y + b.height + gap
    : hi > b.y - gap && lo < b.y + b.height + gap && at > b.x - gap && at < b.x + b.width + gap

/**
 * `(lane, end)` → cost of one stretch of a way, the first or last one (`end`)
 * or not. What runs along the `bundle` counts for little of its length.
 */
function stretchCost(from, to, boxes, { joined, apart, frames }, bundle) {
  const own = (b) =>
    [from.x, to.x].some((x) => near(x, b.x) || near(x, b.x + b.width)) &&
    [from.y, to.y].some((y) => y > b.y && y < b.y + b.height)
  const walls = boxes.map((box) => ({ box, title: box.title, mine: own(box) }))
  const beside = [
    ...apart.map((l) => ({ ...l, weight: SHARED })),
    ...frames.map((l) => ({ ...l, weight: ALONG_FRAME })),
  ]
  const byWay = (list) => ({ flat: list.filter((l) => l.flat), up: list.filter((l) => !l.flat) })
  const [lines, alongside] = [byWay([...joined, ...apart]), byWay(beside)]
  return (l, end = false) => {
    let cost = l.hi - l.lo - TOGETHER * bundle.along(l)
    for (const { box, title, mine } of walls) {
      if (!nears(l, box, NEXT_TO)) continue
      if (nears(l, box, -INSIDE)) cost += title ? OVER_TITLE : HIT
      else if (!title && !(mine && end)) cost += nears(l, box, BESIDE) ? TOUCHING : CLOSE
    }
    const [lo, hi] = [l.lo + 0.5, l.hi - 0.5]
    for (const o of l.flat ? lines.up : lines.flat)
      if (o.at > lo && o.at < hi && l.at > o.lo + 0.5 && l.at < o.hi - 0.5) cost += CROSSING
    for (const o of l.flat ? alongside.flat : alongside.up)
      if (Math.abs(l.at - o.at) < LANE - 1) cost += shared(l, o) * o.weight
    return cost
  }
}
