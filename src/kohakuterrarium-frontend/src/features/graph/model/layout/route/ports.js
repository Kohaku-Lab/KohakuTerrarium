/**
 * Right-angle routes from port to port: out of one node and into another the
 * way the drawing runs, around whatever lies between. Pure.
 */

import { measureLayout, segmentsCross, sharedRun } from "@/features/graph/model/layout/metrics"
import { groupBackdrops } from "@/features/graph/model/layout/place/elk"
import { portPoint, withPorts } from "@/features/graph/model/ports"

const STUB = 22
const LANE = 10
const LEAST = 12
const LANES = 3
const CLEAR = 16
const NEXT_TO = 14
const INSIDE = 3
const ROUNDS = 4
const HIT = 100000
const CLOSE = 600
const BEND = 24
const CROSSING = 160
const SHARED = 4
const TITLE = 36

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

const turn = ({ x, y }) => ({ x: y, y: x })
const turnBox = (b) => ({ ...b, x: b.y, y: b.x, width: b.height, height: b.width })

/**
 * Route from `from` to `to`, leaving the one and entering the other in
 * `direction`. `boxes`: every node, the two ends included, and with `title`
 * what a line had better not cover; `others`: routes drawn already, `{points, joined}`; one that is `joined` shares a port and
 * its kind with this one and may share its way.
 */
export function portRoute(from, to, direction, boxes = [], others = []) {
  if (direction !== "down") return routeRight(from, to, boxes, others)
  const turned = others.map((o) => ({ ...o, points: o.points.map(turn) }))
  return routeRight(turn(from), turn(to), boxes.map(turnBox), turned).map(turn)
}

function routeRight(from, to, boxes, others) {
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
  const rows = new Set([(from.y + to.y) / 2])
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
  const score = scorer(from, to, boxes, others)
  const best = cheapest(candidates, score)
  if (best.score < HIT) return best.points
  // A node lies beside an end: the line first passes it, then turns to the other end.
  candidates.length = 0
  for (const x of walls) {
    if (x <= to.x - CLEAR) around(from.x + STUB, x)
    if (x >= from.x + CLEAR) around(x, to.x - STUB)
  }
  return cheapest(candidates, score, best).points
}

function cheapest(candidates, score, best = { score: Infinity }) {
  // Shortest first: once the way alone costs more than the best, no later one can win.
  const ways = candidates.map((candidate) => {
    const points = tidy(candidate)
    let way = (points.length - 2) * BEND
    for (let i = 1; i < points.length; i++)
      way += Math.abs(points[i].x - points[i - 1].x) + Math.abs(points[i].y - points[i - 1].y)
    return { points, way }
  })
  for (const { points, way } of ways.sort((a, b) => a.way - b.way)) {
    if (way >= best.score) break
    const cost = score(points, way, best.score)
    if (cost < best.score) best = { points, score: cost }
  }
  return best
}

/** `(points, way, limit)` → cost of a route of length `way`; at `limit` it is not looked at further. */
function scorer(from, to, boxes, others) {
  const own = (b) =>
    [from.x, to.x].some((x) => near(x, b.x) || near(x, b.x + b.width)) &&
    [from.y, to.y].some((y) => y > b.y && y < b.y + b.height)
  const walls = boxes.map((box) => ({ box, title: box.title, mine: own(box) }))
  const drawn = others.map((o) => ({ joined: o.joined, segs: segments(o.points) }))
  return (points, way, limit) => {
    const segs = segments(points)
    let cost = way
    for (const [i, s] of segs.entries())
      for (const { box, title, mine } of walls) {
        if (!meets(s, box, NEXT_TO)) continue
        if (meets(s, box, -INSIDE)) cost += title ? CLOSE : HIT
        else if (!title && !(mine && (i === 0 || i === segs.length - 1))) cost += CLOSE
        if (cost >= limit) return cost
      }
    for (const { joined, segs: theirs } of drawn)
      for (const s of segs)
        for (const o of theirs) {
          if (segmentsCross(s, o)) cost += CROSSING
          if (!joined) cost += sharedRun(s, o) * SHARED
          if (cost >= limit) return cost
        }
    return cost
  }
}

const at = (p, q) => near(p.x, q.x) && near(p.y, q.y)

/**
 * The routes of a drawing, every edge with `ends` running from port to port:
 * a route that does so already and crosses no node stays as it is. Lines keep
 * off the titles of `groups`. `quick` leads each line once only.
 */
export function portRoutes(edges, boxes, routes, direction, { groups = [], quick = false } = {}) {
  const out = new Map(routes)
  const list = [...boxes.values()]
  const titles = groupBackdrops(groups, boxes).map((g) => ({
    x: g.x,
    y: g.y,
    width: g.width,
    height: TITLE,
    title: true,
  }))
  const open = []
  let kept = []
  for (const e of edges) {
    if (!e.ends || !boxes.has(e.ends[0].id) || !boxes.has(e.ends[1].id)) continue
    const points = out.get(e.id)
    const [from, to] = e.ends.map((end) => portPoint(boxes.get(end.id), end, direction))
    const fits = points && at(points[0], from) && at(points[points.length - 1], to)
    const clear = fits && !segments(points).some((s) => list.some((b) => meets(s, b, -INSIDE)))
    if (clear) kept.push({ id: e.id, ends: e.ends, direct: e.kind === "direct", points })
    else open.push({ e, from, to })
  }
  const samePort = (a, b) => a.id === b.id && a.port === b.port
  // Short ways first: the long ones have more room to go around them.
  const reach = ({ from, to }) => Math.abs(from.x - to.x) + Math.abs(from.y - to.y)
  open.sort((a, b) => reach(a) - reach(b))
  // The first lines were led before the last ones lay there, so all are led again until none moves.
  for (let round = 0; round < (quick ? 1 : ROUNDS); round++) {
    let moved = false
    for (const { e, from, to } of open) {
      kept = kept.filter((k) => k.id !== e.id)
      const others = kept.map((k) => ({
        points: k.points,
        joined:
          k.direct === (e.kind === "direct") &&
          (samePort(k.ends[0], e.ends[0]) || samePort(k.ends[1], e.ends[1])),
      }))
      const points = portRoute(from, to, direction, [...list, ...titles], others)
      moved ||= JSON.stringify(points) !== JSON.stringify(out.get(e.id))
      out.set(e.id, points)
      kept.push({ id: e.id, ends: e.ends, direct: e.kind === "direct", points })
    }
    if (!moved) break
  }
  return out
}

/** The way a chosen layout runs: "down" or "right". */
export const directionOf = (chosen) => (/^layered-down/.test(chosen || "") ? "down" : "right")

/**
 * A finished layout with its lines led from port to port, measured as it is
 * then drawn. Direct reach, which places nothing, is not measured either.
 */
export function throughPorts(projection, laid, { aspect } = {}) {
  const direction = directionOf(laid.chosen)
  const edges = withPorts(projection, laid.boxes, direction)
  const routes = portRoutes(edges, laid.boxes, laid.routes, direction, {
    groups: projection.groups,
  })
  const drawn = edges
    .filter((e) => e.ends && laid.routes.has(e.id))
    .map((e) => ({
      id: e.id,
      source: e.ends[0].id,
      target: e.ends[1].id,
      points: routes.get(e.id),
    }))
  return { ...laid, routes, metrics: measureLayout(laid.boxes, drawn, { aspect }) }
}
