/**
 * The lines of a view on a canvas: which ports each joins, the way it takes
 * between them and its shape. The one place that follows the chosen kind of line.
 */

import { computed } from "vue"

import { bendAround } from "@/features/graph/model/layout/route/floating"
import { needsWay, shapeOf } from "@/features/graph/model/layout/route/lines"
import {
  directionOf,
  heldRoutes,
  labelsOn,
  portRoutes,
} from "@/features/graph/model/layout/route/ports"
import { orthogonalRoute, routeMidpoint } from "@/features/graph/model/layout/route/route"
import { portRoute } from "@/features/graph/model/layout/route/way"
import { portPoint, withPorts } from "@/features/graph/model/ports"

/**
 * @param view    per-surface view store
 * @param drawing computed {nodes, edges, groups}, and `dock` / `bundles` where lines carry labels
 * @param closed  computed Map(id → box) with every node closed
 * @param boxes   computed Map(id → box) as shown
 * @param heldId  computed id of the node being dragged, or null
 * @param routes  ref Map(edge id → points) laid out with the nodes
 * @param chosen  ref name of the chosen layout
 */
export function useLines({ view, drawing, closed, boxes, heldId, routes, chosen }) {
  const direction = computed(() => directionOf(chosen.value))
  const lines = computed(() => withPorts(drawing.value, closed.value, direction.value))

  // What the ways and labels follow. The state of a creature changes far more often than this does.
  const geometry = computed((before) => {
    const { nodes, groups, bundles = [], dock = null } = drawing.value
    const now = { lines: lines.value, boxes: boxes.value, groups, bundles, dock }
    const key = JSON.stringify([
      [...now.boxes],
      now.lines.map(({ id, kind, mode, ends, source, target, layoutLabel, layoutReverse }) => [
        id,
        kind,
        mode,
        ends,
        source,
        target,
        layoutLabel,
        layoutReverse,
      ]),
      groups.map((g) => [g.id, g.collapsed, g.top, g.creatureIds, g.channelIds, g.extraIds]),
      bundles,
      dock,
    ])
    return before?.key === key ? before : { ...now, nodes, key }
  })

  // Lines are led anew with a new arrangement; until then each keeps the way it has.
  const led = computed((before) => {
    if (!needsWay(view.edgeStyle)) return null
    const { lines: edges, boxes: at, groups } = geometry.value
    const now = { from: routes.value, direction: direction.value, boxes: at }
    const holds = before && before.from === now.from && before.direction === now.direction
    now.detours = new Map(holds ? before.detours : [])
    now.ways = holds
      ? heldRoutes(edges, at, before.ways, before.boxes, now.direction, {
          groups,
          detours: now.detours,
        })
      : portRoutes(edges, at, now.from, now.direction, { groups })
    return now
  })
  const ways = computed(() => led.value?.ways || new Map())

  // During a drag a label stays while its line does, and else rides on the middle of it.
  let settled = { ways: new Map(), labels: new Map() }
  const labels = computed(() => {
    if (!ways.value.size) return new Map()
    if (heldId.value) {
      const { ways: old, labels: at } = settled
      const lies = (id) => JSON.stringify(old.get(id)) === JSON.stringify(ways.value.get(id))
      return new Map([...at].filter(([id]) => lies(id)))
    }
    const { lines: edges, ...drawn } = geometry.value
    settled = {
      ways: ways.value,
      labels: labelsOn({ ...drawn, edges }, drawn.boxes, ways.value).labels,
    }
    return settled.labels
  })

  /** Whether the text of `e` stands on its line; lines that run together share one. */
  const isLabelled = (e) => !ways.value.size || labels.value.has(e.id) || settled.labels.has(e.id)

  const others = (e) =>
    [...boxes.value].filter(([id]) => id !== e.source && id !== e.target).map(([, box]) => box)

  /** What a line `e` of `lines` is drawn with (see `edgeElement`). */
  function drawnBy(e) {
    const [source, target] = e.ends ? e.ends.map((end) => end.id) : [e.source, e.target]
    const [a, b] = [boxes.value.get(source), boxes.value.get(target)]
    if (e.bud) return { source, target, bend: bendAround(a, b, others(e)) }
    const points = ways.value.get(e.id) || (e.ends ? null : orthogonalRoute(a, b))
    return {
      source,
      target,
      ports: e.ends?.map((end) => portPoint(boxes.value.get(end.id), end, direction.value)),
      points,
      labelPos: labels.value.get(e.id) || (points && routeMidpoint(points)),
      line: view.edgeStyle,
      direction: direction.value,
    }
  }

  /** Path from the point `a` to `b` in the shape a line there will have, around `walls`. */
  function pathBetween(a, b, walls = []) {
    const points = needsWay(view.edgeStyle) ? portRoute(a, b, direction.value, walls) : null
    return shapeOf(view.edgeStyle, [a, b], points, direction.value).path
  }

  return { direction, lines, labels, isLabelled, drawnBy, pathBetween }
}
