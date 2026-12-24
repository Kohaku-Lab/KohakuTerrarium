/**
 * Right-angle routes from port to port: out of one node and into another the
 * way the drawing runs, around whatever lies between. Pure.
 */

import { measureLayout } from "@/features/graph/model/layout/metrics"
import { labelDrawing } from "@/features/graph/model/layout/labels"
import { groupBackdrops } from "@/features/graph/model/layout/place/elk"
import {
  INSIDE,
  LANE,
  STUB,
  covered,
  lanesOf,
  meets,
  near,
  portRoute,
  segments,
} from "@/features/graph/model/layout/route/way"
import { portPoint, withPorts } from "@/features/graph/model/ports"

const ROUNDS = 4
const TITLE = 36
const TURNED_BACK = 1500
/** Between the title of a group and its members: two lines that enter from above, side by side. */
const HEADROOM = TITLE + STUB + LANE + 2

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
        const had = kept.has(e.id) || quick ? out.get(e.id) : null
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
