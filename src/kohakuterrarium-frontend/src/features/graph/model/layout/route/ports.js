/**
 * Right-angle routes from port to port: out of one node and into another the
 * way the drawing runs, around whatever lies between. Pure.
 */

import { measureLayout } from "@/features/graph/model/layout/metrics"
import { labelDrawing } from "@/features/graph/model/layout/labels"
import { groupBackdrops, groupTop } from "@/features/graph/model/layout/place/elk"
import { followed } from "@/features/graph/model/layout/route/follow"
import { sameWay, setFree } from "@/features/graph/model/layout/route/free"
import { INSIDE, near } from "@/features/graph/model/layout/route/stretch"
import {
  CLEAR,
  LANE,
  STUB,
  covered,
  detourOf,
  isShutIn,
  lanesOf,
  meets,
  portRoute,
  segments,
  turn,
  turnBox,
  turnLane,
} from "@/features/graph/model/layout/route/way"
import { portPoint, withPorts } from "@/features/graph/model/ports"

const ROUNDS = 4
const TITLE = 36
const TURNED_BACK = 1500
/** How near a node has to pass a line for its way to be looked at again. */
const PASSING = 60
/** How much more of a detour a way may become before its line takes another: a share of the best way, and this much. */
const HOLD = 0.25
const LEAVE = 150
/** Between the title of a group and its members: two lines that enter from above, side by side. */
const HEADROOM = TITLE + STUB + LANE + 2

/** Height of the title of `group`, with the gap down to its members where that is too narrow for a line. */
const titleHeight = (group) => (groupTop(group) - TITLE < CLEAR ? groupTop(group) : TITLE)

const at = (p, q) => near(p.x, q.x) && near(p.y, q.y)

/** Nodes and titles lines keep off, and the frames of `groups`, along which none runs: the two would read as one. */
function aroundOf(boxes, groups) {
  const backdrops = groupBackdrops(groups, boxes)
  const frames = backdrops.flatMap(({ x, y, width, height }) => [
    { flat: true, at: y, lo: x, hi: x + width },
    { flat: true, at: y + height, lo: x, hi: x + width },
    { flat: false, at: x, lo: y, hi: y + height },
    { flat: false, at: x + width, lo: y, hi: y + height },
  ])
  const titles = backdrops.map(({ group, x, y, width }) => ({
    x,
    y,
    width,
    height: titleHeight(group),
    title: true,
  }))
  return { walls: [...boxes.values(), ...titles], frames }
}

/** `edges` that join two ports of nodes that are there, with the points they run `from` and `to`. */
const joining = (edges, boxes, direction) =>
  edges
    .filter((e) => e.ends && boxes.has(e.ends[0].id) && boxes.has(e.ends[1].id))
    .map((e) => {
      const [from, to] = e.ends.map((end) => portPoint(boxes.get(end.id), end, direction))
      return { e, from, to }
    })

const crosses = (points, walls) =>
  segments(points).some((s) => walls.some((b) => meets(s, b, -INSIDE)))

/**
 * Lead the `open` lines, one after the other and up to `rounds` times, among
 * all `lines` of the drawing. `out` holds the points of those that have a way,
 * and gets the new ones.
 */
function lead(open, lines, out, direction, { walls, frames }, rounds) {
  const kept = new Map()
  const keep = (e, points) =>
    kept.set(e.id, { ends: e.ends, direct: e.kind === "direct", lanes: lanesOf(points) })
  const waiting = new Set(open)
  for (const l of lines) if (!waiting.has(l) && out.has(l.e.id)) keep(l.e, out.get(l.e.id))
  const samePort = (a, b) => a.id === b.id && a.port === b.port
  const reach = ({ from, to }) => Math.abs(from.x - to.x) + Math.abs(from.y - to.y)
  const leadAll = (family, among) => {
    // The first lines were led before the last ones lay there, so all are led again until none moves.
    for (let round = 0; round < rounds; round++) {
      let moved = false
      for (const { e, from, to } of family) {
        const had = kept.has(e.id) || rounds === 1 ? out.get(e.id) : null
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
  const sorted = [...open].sort((a, b) => reach(a) - reach(b))
  leadAll(
    sorted.filter(({ e }) => e.kind !== "direct"),
    (k) => !k.direct,
  )
  // Direct lines make way for the rest, which lies as it would without them.
  leadAll(
    sorted.filter(({ e }) => e.kind === "direct"),
    () => true,
  )
}

/** Put the bends of `lines` into the free space around them (see `setFree`), each at most `limitOf(id)` away. */
function free(lines, out, direction, { walls, frames }, limitOf = () => Infinity) {
  const down = direction === "down"
  const shared = ({ kind }, { id, port }) => `${kind === "direct"}|${id}|${port}`
  const freed = setFree(
    lines.map(({ e }) => ({
      points: down ? out.get(e.id).map(turn) : out.get(e.id),
      keys: e.ends.map((end) => shared(e, end)),
      limit: limitOf(e.id),
    })),
    down ? walls.map(turnBox) : walls,
    down ? frames.map(turnLane) : frames,
  )
  lines.forEach(({ e }, i) => out.set(e.id, down ? freed[i].map(turn) : freed[i]))
}

/**
 * The routes of a drawing, every edge with `ends` running from port to port:
 * a route that does so already and crosses no node or title keeps its way. Lines
 * keep off the titles of `groups`, and their bends off the nodes. `quick` leads
 * each line once only and leaves it there.
 */
export function portRoutes(edges, boxes, routes, direction, { groups = [], quick = false } = {}) {
  const out = new Map(routes)
  const around = aroundOf(boxes, groups)
  const lines = joining(edges, boxes, direction)
  const open = lines.filter(({ e, from, to }) => {
    const points = out.get(e.id)
    const fits = points && at(points[0], from) && at(points[points.length - 1], to)
    return !fits || crosses(points, around.walls)
  })
  if (!open.length) return out
  lead(open, lines, out, direction, around, quick ? 1 : ROUNDS)
  if (!quick) free(lines, out, direction, around)
  return out
}

/** `work` done when its value is first asked for, and once. */
function once(work) {
  let value
  return () => (value ??= work())
}

/** How far the node that moved or grew most did so, and the places that such nodes left or came to. */
function movesOf(before, boxes) {
  let far = 0
  const places = []
  const moved = new Set()
  for (const [id, b] of boxes) {
    const a = before.get(id)
    if (!a) continue
    const by = Math.max(
      Math.abs(a.x - b.x),
      Math.abs(a.y - b.y),
      Math.abs(a.x + a.width - b.x - b.width),
      Math.abs(a.y + a.height - b.y - b.height),
    )
    if (!by) continue
    far = Math.max(far, by)
    places.push(a, b)
    moved.add(id)
  }
  return { far, places, moved }
}

/**
 * The lines `drawn` between the nodes `before`, now that those lie as in
 * `boxes`: each keeps its way and goes no farther than the nodes did, until that
 * way is lost or has become a much longer detour than it was when it was
 * taken. Where no node moved no line does; lines that were not there are led
 * among the others. `detours` (Map id → () => px) keeps what each line began with.
 */
export function heldRoutes(
  edges,
  boxes,
  drawn,
  before,
  direction,
  { groups = [], detours = new Map() } = {},
) {
  const lines = joining(edges, boxes, direction)
  const { far, places, moved } = movesOf(before, boxes)
  const down = direction === "down"
  const wasAt = (end, p) =>
    before.has(end.id) && at(portPoint(before.get(end.id), end, direction), p)
  const follow = ({ e, from, to }) => {
    const had = drawn.get(e.id)
    // The line may join other ports than it did.
    if (!had || !wasAt(e.ends[0], had[0]) || !wasAt(e.ends[1], had[had.length - 1])) return null
    if (!far) return had
    if (!down) return followed(had, from, to, far)
    return followed(had.map(turn), turn(from), turn(to), far)?.map(turn)
  }
  const out = new Map()
  for (const e of edges)
    if (!e.ends && drawn.has(e.id) && !moved.has(e.source) && !moved.has(e.target))
      out.set(e.id, drawn.get(e.id))
  const anew = new Set()
  for (const l of lines) {
    const way = follow(l)
    if (way) out.set(l.e.id, way)
    // Another number of bends, or none yet: those that come lie where the line is.
    const had = drawn.get(l.e.id)
    if (!way || way.length !== had.length || had.length === 2) anew.add(l.e.id)
  }
  const fresh = lines.filter(({ e }) => !out.has(e.id))
  if (!far && !fresh.length) return out
  for (const { e } of fresh) detours.delete(e.id)

  const around = aroundOf(boxes, groups)
  const limitOf = (id) => (anew.has(id) ? Infinity : far)
  const led = lines.filter(({ e }) => out.has(e.id))
  if (far) free(led, out, direction, around, limitOf)
  const settled = new Map(out)
  const touched = led.filter(
    ({ e }) =>
      e.ends.some((end) => moved.has(end.id)) ||
      crosses(out.get(e.id), around.walls) ||
      segments(out.get(e.id)).some((s) => places.some((b) => meets(s, b, PASSING))),
  )
  let wallsBefore = null
  const leaves = ({ e, from, to }) => {
    if (!detours.has(e.id)) {
      wallsBefore ??= aroundOf(before, groups).walls
      const walls = wallsBefore
      detours.set(
        e.id,
        once(() => detourOf(drawn.get(e.id), direction, walls).by),
      )
    }
    if (crosses(out.get(e.id), around.walls)) return !isShutIn(from, to, direction, around.walls)
    const allowed = (best) => LEAVE + HOLD * best
    const now = detourOf(out.get(e.id), direction, around.walls, allowed)
    return !!now && now.by - detours.get(e.id)() > allowed(now.best)
  }
  const leaving = touched.filter(leaves)
  lead([...fresh, ...leaving], lines, out, direction, around, 1)
  const passed = down ? around.walls.map(turnBox) : around.walls
  for (const { e } of leaving) {
    const [had, now] = [settled.get(e.id), out.get(e.id)]
    const same = down ? sameWay(had.map(turn), now.map(turn), passed) : sameWay(had, now, passed)
    // Where there is no way out, or none but the one it has, it stays.
    const stuck = crosses(now, around.walls)
    if (same || stuck) out.set(e.id, had)
    const taken = out.get(e.id)
    if (!stuck)
      detours.set(
        e.id,
        once(() => detourOf(taken, direction, around.walls).by),
      )
  }
  const changed = lines.filter(({ e }) => out.get(e.id) !== settled.get(e.id))
  if (!changed.length) return out
  for (const { e } of changed) anew.add(e.id)
  for (const { e } of lines) if (!anew.has(e.id)) out.set(e.id, settled.get(e.id))
  free(lines, out, direction, around, (id) => (anew.has(id) ? Infinity : fresh.length ? LANE : 0))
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
