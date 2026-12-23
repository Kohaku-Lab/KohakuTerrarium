/**
 * Right-angle routes from port to port: out of the right side of one node,
 * into the left side of another, around whatever lies between. Pure.
 */

import { segmentHitsBox, segmentsCross, sharedRun } from "@/features/graph/model/layout/metrics"
import { portPoint } from "@/features/graph/model/ports"

const STUB = 22
const LANE = 10
const LANES = 3
const CLEAR = 16
const NEXT_TO = 14
const HIT = 100000
const CLOSE = 600
const BEND = 24
const CROSSING = 160
const SHARED = 4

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

const segments = (points) => points.slice(1).map((p, i) => [points[i], p])

/**
 * Route from `from` (a point, leaving to the right) to `to` (entered from the
 * left). `boxes`: every node, the two ends included; `others`: routes drawn
 * already, `{points, joined}`; one that is `joined` shares a port and its kind
 * with this one and may share its way.
 */
export function portRoute(from, to, boxes = [], others = []) {
  const own = (b) =>
    [from.x, to.x].some((x) => near(x, b.x) || near(x, b.x + b.width)) &&
    [from.y, to.y].some((y) => y > b.y && y < b.y + b.height)
  const lanes = [...Array(LANES)].map((_, i) => i * LANE)
  const candidates = []
  const span = to.x - from.x
  if (span >= 2 * STUB) {
    const turns = new Set([from.x + span / 2, to.x - STUB])
    for (const l of lanes) turns.add(from.x + STUB + l).add(to.x - STUB - l)
    for (const b of boxes) turns.add(b.x - CLEAR).add(b.x + b.width + CLEAR)
    for (const x of turns)
      if (x >= from.x + CLEAR && x <= to.x - CLEAR)
        candidates.push([from, { x, y: from.y }, { x, y: to.y }, to])
  }
  const rows = new Set([(from.y + to.y) / 2])
  for (const b of boxes)
    for (const l of lanes) rows.add(b.y - CLEAR - l).add(b.y + b.height + CLEAR + l)
  for (const y of rows)
    for (const l of lanes)
      candidates.push([
        from,
        { x: from.x + STUB + l, y: from.y },
        { x: from.x + STUB + l, y },
        { x: to.x - STUB - l, y },
        { x: to.x - STUB - l, y: to.y },
        to,
      ])
  const drawn = others.map((o) => ({ joined: o.joined, segs: segments(o.points) }))
  let best = null
  for (const candidate of candidates) {
    const points = tidy(candidate)
    const segs = segments(points)
    let score = (points.length - 2) * BEND
    for (const [a, b] of segs) score += Math.abs(a.x - b.x) + Math.abs(a.y - b.y)
    if (best && score >= best.score) continue
    for (const s of segs)
      for (const b of boxes) {
        if (segmentHitsBox(s, b)) score += HIT
        else if (!own(b) && segmentHitsBox(s, b, -NEXT_TO)) score += CLOSE
      }
    if (best && score >= best.score) continue
    for (const { joined, segs: theirs } of drawn)
      for (const s of segs)
        for (const o of theirs) {
          if (segmentsCross(s, o)) score += CROSSING
          if (!joined) score += sharedRun(s, o) * SHARED
        }
    if (!best || score < best.score) best = { points, score }
  }
  return best.points
}

const at = (p, q) => near(p.x, q.x) && near(p.y, q.y)

/**
 * The routes of a drawing, every edge with `ends` running from port to port:
 * a route that does so already and crosses no node stays as it is. With
 * `all`, edges without a route get one too.
 */
export function portRoutes(edges, boxes, routes, { all = false } = {}) {
  const out = new Map(routes)
  const list = [...boxes.values()]
  const open = []
  const kept = []
  for (const e of edges) {
    if (!e.ends || !boxes.has(e.ends[0].id) || !boxes.has(e.ends[1].id)) continue
    const points = out.get(e.id)
    if (!points && !all) continue
    const [from, to] = e.ends.map((end) => portPoint(boxes.get(end.id), end))
    const fits = points && at(points[0], from) && at(points[points.length - 1], to)
    const clear = fits && !segments(points).some((s) => list.some((b) => segmentHitsBox(s, b)))
    if (clear) kept.push({ ends: e.ends, direct: e.kind === "direct", points })
    else open.push({ e, from, to })
  }
  const samePort = (a, b) => a.id === b.id && a.port === b.port
  // Short ways first: the long ones have more room to go around them.
  const reach = ({ from, to }) => Math.abs(from.x - to.x) + Math.abs(from.y - to.y)
  for (const { e, from, to } of open.sort((a, b) => reach(a) - reach(b))) {
    const others = kept.map((k) => ({
      points: k.points,
      joined:
        k.direct === (e.kind === "direct") &&
        (samePort(k.ends[0], e.ends[0]) || samePort(k.ends[1], e.ends[1])),
    }))
    const points = portRoute(from, to, list, others)
    out.set(e.id, points)
    kept.push({ ends: e.ends, direct: e.kind === "direct", points })
  }
  return out
}

/** The straight line of every edge with `ends`. */
export function straightRoutes(edges, boxes) {
  return new Map(
    edges
      .filter((e) => e.ends && e.kind !== "direct" && e.ends.every((end) => boxes.has(end.id)))
      .map((e) => [e.id, e.ends.map((end) => portPoint(boxes.get(end.id), end))]),
  )
}
