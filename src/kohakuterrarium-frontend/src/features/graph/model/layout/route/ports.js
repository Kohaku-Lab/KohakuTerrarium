/**
 * Right-angle routes from port to port: out of one node and into another the
 * way the drawing runs, around whatever lies between. Pure.
 */

import { measureLayout } from "@/features/graph/model/layout/metrics"
import { labelDrawing } from "@/features/graph/model/layout/labels"
import { groupBackdrops } from "@/features/graph/model/layout/place/elk"
import { portPoint, withPorts } from "@/features/graph/model/ports"

const STUB = 22
const LANE = 10
const LEAST = 12
const LANES = 4
const CLEAR = 16
const NEXT_TO = 14
const BESIDE = 5
const INSIDE = 3
const ROUNDS = 4
const HIT = 100000
const CLOSE = 600
const TOUCHING = 3000
const BEND = 24
const CROSSING = 160
const SHARED = 4
const ALONG_FRAME = 20
const TOGETHER = 0.95
const TITLE = 36
const OVER_TITLE = 12000
const TURNED_BACK = 1500
/** Between the title of a group and its members: two lines that enter from above, side by side. */
const HEADROOM = TITLE + STUB + LANE + 2

const near = (a, b) => Math.abs(a - b) < 0.5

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
const meets = ([a, b], box, gap) =>
  Math.max(a.x, b.x) > box.x - gap &&
  Math.min(a.x, b.x) < box.x + box.width + gap &&
  Math.max(a.y, b.y) > box.y - gap &&
  Math.min(a.y, b.y) < box.y + box.height + gap

const segments = (points) => points.slice(1).map((p, i) => [points[i], p])

/** A right-angled stretch as the row or column (`flat` or not) it lies in, `at`, and its span. */
function laneOf([a, b]) {
  const flat = near(a.y, b.y)
  const [from, to, at] = flat ? [a.x, b.x, a.y] : [a.y, b.y, a.x]
  return { flat, at, lo: Math.min(from, to), hi: Math.max(from, to) }
}

const lanesOf = (points) => segments(points).map(laneOf)

/** How far two spans run along each other. */
const shared = (a, b) => Math.max(0, Math.min(a.hi, b.hi) - Math.max(a.lo, b.lo))

/** The same rows and columns with every stretch that several lanes cover taken once. */
function covered(lanes) {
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
  const candidates = []
  if (span >= 2 * STUB) {
    const turns = new Set([from.x + span / 2, ...walls])
    for (const l of lanes) turns.add(from.x + STUB + l).add(to.x - STUB - l)
    for (const x of turns)
      if (x >= from.x + CLEAR && x <= to.x - CLEAR)
        candidates.push([from, { x, y: from.y }, { x, y: to.y }, to])
  }
  // Two ports that nearly touch: straight across, however little room there is.
  else if (span >= LEAST)
    candidates.push([
      from,
      { x: from.x + span / 2, y: from.y },
      { x: from.x + span / 2, y: to.y },
      to,
    ])
  const bundle = bundleOf(lying.joined)
  for (const x of bundle.columns)
    if (x >= from.x + CLEAR && x <= to.x - CLEAR)
      candidates.push([from, { x, y: from.y }, { x, y: to.y }, to])
  const rows = new Set([(from.y + to.y) / 2, ...bundle.rows])
  for (const b of boxes)
    for (const l of lanes) rows.add(b.y - CLEAR - l).add(b.y + b.height + CLEAR + l)
  const around = (x0, x1) => {
    for (const y of rows)
      candidates.push([
        from,
        { x: x0, y: from.y },
        { x: x0, y },
        { x: x1, y },
        { x: x1, y: to.y },
        to,
      ])
  }
  for (const l of lanes) around(from.x + STUB + l, to.x - STUB - l)
  for (const x of bundle.columns) {
    if (x >= from.x + CLEAR) around(x, to.x - STUB)
    if (x <= to.x - CLEAR) around(from.x + STUB, x)
  }
  const score = scorer(from, to, boxes, lying)
  // The route it had is a good one already: what costs more need not be looked at.
  const had = before ? cheapest([before], score, bundle) : undefined
  const best = cheapest(candidates, score, bundle, had)
  if (best.score < HIT) return best.points
  // A node lies beside an end: the line first passes it, then turns to the other end.
  candidates.length = 0
  for (const x of walls) {
    if (x <= to.x - CLEAR) around(from.x + STUB, x)
    if (x >= from.x + CLEAR) around(x, to.x - STUB)
  }
  return cheapest(candidates, score, bundle, best).points
}

/** The best of `candidates`; what one runs along the `bundle` counts for little of its length. */
function cheapest(candidates, score, bundle, best = { score: Infinity }) {
  // Shortest first: once the way alone costs more than the best, no later one can win.
  const ways = candidates.map((candidate) => {
    const points = tidy(candidate)
    const lanes = lanesOf(points)
    let way = (points.length - 2) * BEND
    for (const l of lanes) way += l.hi - l.lo - TOGETHER * bundle.along(l)
    return { points, lanes, way }
  })
  for (const { points, lanes, way } of ways.sort((a, b) => a.way - b.way)) {
    if (way >= best.score) break
    const cost = score(points, lanes, way, best.score)
    if (cost < best.score) best = { points, score: cost }
  }
  return best
}

/** `(points, lanes, way, limit)` → cost of a route of length `way`; at `limit` it is not looked at further. */
function scorer(from, to, boxes, { joined, apart, frames }) {
  const own = (b) =>
    [from.x, to.x].some((x) => near(x, b.x) || near(x, b.x + b.width)) &&
    [from.y, to.y].some((y) => y > b.y && y < b.y + b.height)
  const walls = boxes.map((box) => ({ box, title: box.title, mine: own(box) }))
  const drawn = [
    ...joined.map((l) => ({ ...l, beside: 0 })),
    ...apart.map((l) => ({ ...l, beside: SHARED })),
    ...frames.map((l) => ({ ...l, beside: ALONG_FRAME, frame: true })),
  ]
  return (points, lanes, way, limit) => {
    const segs = segments(points)
    let cost = way
    for (const [i, s] of segs.entries())
      for (const { box, title, mine } of walls) {
        if (!meets(s, box, NEXT_TO)) continue
        if (meets(s, box, -INSIDE)) cost += title ? OVER_TITLE : HIT
        else if (!title && !(mine && (i === 0 || i === segs.length - 1)))
          cost += meets(s, box, BESIDE) ? TOUCHING : CLOSE
        if (cost >= limit) return cost
      }
    for (const l of lanes)
      for (const o of drawn) {
        if (l.flat !== o.flat) {
          if (
            !o.frame &&
            o.at > l.lo + 0.5 &&
            o.at < l.hi - 0.5 &&
            l.at > o.lo + 0.5 &&
            l.at < o.hi - 0.5
          )
            cost += CROSSING
        } else if (o.beside && Math.abs(l.at - o.at) < LANE - 1) cost += shared(l, o) * o.beside
        if (cost >= limit) return cost
      }
    return cost
  }
}

const at = (p, q) => near(p.x, q.x) && near(p.y, q.y)

/**
 * The routes of a drawing, every edge with `ends` running from port to port:
 * a route that does so already and crosses no node or title stays as it is. Lines keep
 * off the titles of `groups`. `quick` leads each line once only.
 */
export function portRoutes(edges, boxes, routes, direction, { groups = [], quick = false } = {}) {
  const out = new Map(routes)
  const list = [...boxes.values()]
  const backdrops = groupBackdrops(groups, boxes)
  // No line runs along the frame of a group: the two would read as one.
  const frames = backdrops.flatMap(({ x, y, width, height }) => [
    { flat: true, at: y, lo: x, hi: x + width },
    { flat: true, at: y + height, lo: x, hi: x + width },
    { flat: false, at: x, lo: y, hi: y + height },
    { flat: false, at: x + width, lo: y, hi: y + height },
  ])
  const titles = backdrops.map((g) => ({
    x: g.x,
    y: g.y,
    width: g.width,
    height: TITLE,
    title: true,
  }))
  const walls = [...list, ...titles]
  const open = []
  const kept = new Map()
  const keep = (e, points) =>
    kept.set(e.id, { ends: e.ends, direct: e.kind === "direct", lanes: lanesOf(points) })
  for (const e of edges) {
    if (!e.ends || !boxes.has(e.ends[0].id) || !boxes.has(e.ends[1].id)) continue
    const points = out.get(e.id)
    const [from, to] = e.ends.map((end) => portPoint(boxes.get(end.id), end, direction))
    const fits = points && at(points[0], from) && at(points[points.length - 1], to)
    const clear = fits && !segments(points).some((s) => walls.some((b) => meets(s, b, -INSIDE)))
    if (clear) keep(e, points)
    else open.push({ e, from, to })
  }
  const samePort = (a, b) => a.id === b.id && a.port === b.port
  const reach = ({ from, to }) => Math.abs(from.x - to.x) + Math.abs(from.y - to.y)
  const lead = (family, among) => {
    // The first lines were led before the last ones lay there, so all are led again until none moves.
    for (let round = 0; round < (quick ? 1 : ROUNDS); round++) {
      let moved = false
      for (const { e, from, to } of family) {
        const had = kept.has(e.id) ? out.get(e.id) : null
        kept.delete(e.id)
        const [joined, apart] = [[], []]
        for (const k of kept.values()) {
          if (!among(k)) continue
          const together =
            k.direct === (e.kind === "direct") &&
            (samePort(k.ends[0], e.ends[0]) || samePort(k.ends[1], e.ends[1]))
          for (const lane of k.lanes) (together ? joined : apart).push(lane)
        }
        const lying = { joined: covered(joined), apart: covered(apart), frames }
        const points = portRoute(from, to, direction, walls, lying, had)
        moved ||= JSON.stringify(points) !== JSON.stringify(had)
        out.set(e.id, points)
        keep(e, points)
      }
      if (!moved) break
    }
  }
  // Short ways first: the long ones have more room to go around them.
  open.sort((a, b) => reach(a) - reach(b))
  lead(
    open.filter(({ e }) => e.kind !== "direct"),
    (k) => !k.direct,
  )
  // Direct lines make way for the rest, which lies as it would without them.
  lead(
    open.filter(({ e }) => e.kind === "direct"),
    () => true,
  )
  return out
}

/** The groups with the room that lines into their members need in this `direction`. */
export const withHeadroom = (groups, direction) =>
  direction === "down" ? groups.map((g) => ({ ...g, top: HEADROOM })) : groups

/** The way a chosen layout runs: "down" or "right". */
export const directionOf = (chosen) =>
  /^(layered|flow)-down/.test(chosen || "") ? "down" : "right"

/** Where the labels of `drawing` lie on lines led from port to port: {labels: Map id → middle, hits}. */
export const labelsOn = (drawing, boxes, routes) =>
  labelDrawing(
    { ...drawing, edges: drawing.edges.map((e) => ({ ...e, layoutReverse: false })) },
    { boxes, routes },
    { together: true },
  )

/** Whether a route runs against `direction` somewhere. */
const turnsBack = (points, direction) => {
  const along = direction === "down" ? "y" : "x"
  return segments(points).some(([a, b]) => b[along] < a[along] - 0.5)
}

/**
 * A finished layout with its lines led from port to port. The placement
 * "network" knows no direction, so lines to the ports may have to go around
 * its nodes: where it won, the `rivals` are compared again as they are drawn.
 */
export function throughPorts(projection, laid, ctx = {}) {
  if (!/^network/.test(laid.chosen) || !laid.rivals) return ledThrough(projection, laid, ctx)
  const costs = laid.rivals.map((r) => {
    const { routes, metrics } = ledThrough(projection, r, { ...ctx, quick: true })
    const back = [...routes.values()].filter((points) => turnsBack(points, directionOf(r.chosen)))
    return metrics.cost + back.length * TURNED_BACK
  })
  const best = laid.rivals[costs.indexOf(Math.min(...costs))]
  return { ...laid, ...ledThrough(projection, best, ctx) }
}

/**
 * `laid` with its lines led from port to port, measured as it is
 * then drawn. Direct reach, which places nothing, is not measured either.
 */
function ledThrough(projection, laid, { aspect, quick = false }) {
  const direction = directionOf(laid.chosen)
  const groups = projection.ports ? withHeadroom(projection.groups, direction) : projection.groups
  const edges = withPorts(projection, laid.boxes, direction)
  const routes = portRoutes(edges, laid.boxes, laid.routes, direction, {
    groups,
    quick,
  })
  const { hits } = labelsOn({ ...projection, edges, groups }, laid.boxes, routes)
  const drawn = edges
    .filter((e) => e.ends && laid.routes.has(e.id))
    .map((e) => ({
      id: e.id,
      source: e.ends[0].id,
      target: e.ends[1].id,
      points: routes.get(e.id),
    }))
  return { ...laid, routes, metrics: measureLayout(laid.boxes, drawn, { aspect, labelHits: hits }) }
}
