/** Shapes of a line between two ports, and the heads it ends in. Pure. */

import { roundedPath, routeMidpoint } from "@/features/graph/model/layout/route/route"

const RIM = 7
const BOW = 0.45
const LEAST_BOW = 60

const unit = (dx, dy) => {
  const length = Math.hypot(dx, dy) || 1
  return { x: dx / length, y: dy / length }
}

/** One straight line; `leaving` / `entering` are the directions its two heads point in. */
export function straightPath(a, b) {
  const entering = unit(b.x - a.x, b.y - a.y)
  return {
    path: `M ${a.x} ${a.y} L ${b.x} ${b.y}`,
    labelX: (a.x + b.x) / 2,
    labelY: (a.y + b.y) / 2,
    entering,
    leaving: { x: -entering.x, y: -entering.y },
  }
}

/** A curve that leaves `a` and enters `b` in `direction`. */
export function curvedPath(a, b, direction) {
  const way = direction === "down" ? { x: 0, y: 1 } : { x: 1, y: 0 }
  const far = Math.abs((b.x - a.x) * way.x + (b.y - a.y) * way.y)
  const bow = Math.max(LEAST_BOW, far * BOW)
  const [c, d] = [
    { x: a.x + bow * way.x, y: a.y + bow * way.y },
    { x: b.x - bow * way.x, y: b.y - bow * way.y },
  ]
  return {
    path: `M ${a.x} ${a.y} C ${c.x} ${c.y} ${d.x} ${d.y} ${b.x} ${b.y}`,
    labelX: (a.x + b.x) / 2,
    labelY: (a.y + b.y) / 2,
    entering: way,
    leaving: { x: -way.x, y: -way.y },
  }
}

/** Where the two heads of the polyline `points` point: along its last and against its first stretch. */
export function headsOf(points) {
  const [a, b] = points
  const [c, d] = points.slice(-2)
  return { leaving: unit(a.x - b.x, a.y - b.y), entering: unit(d.x - c.x, d.y - c.y) }
}

/** Whether a line of this kind (see EDGE_STYLES of the view store) is led around what lies between its ports. */
export const needsWay = (kind) => kind === "orthogonal"

/** A line of `kind` between the ports `a` and `b`, along `points` when it is led around things. */
export function shapeOf(kind, [a, b], points, direction, labelPos = null) {
  if (kind === "straight") return straightPath(a, b)
  if (kind === "curved") return curvedPath(a, b, direction)
  const at = labelPos || routeMidpoint(points)
  return { path: roundedPath(points), labelX: at.x, labelY: at.y, ...headsOf(points) }
}

/** Length of the head of a line of `width`. */
export const arrowSize = (width) => 7 + width * 1.6

/** Head of a line that ends at `port` in `direction`; its tip touches the rim of the port. */
export function arrowHead(port, direction, size) {
  const tip = { x: port.x - direction.x * RIM, y: port.y - direction.y * RIM }
  const back = { x: tip.x - direction.x * size, y: tip.y - direction.y * size }
  const side = { x: -direction.y * size * 0.55, y: direction.x * size * 0.55 }
  return `M ${tip.x} ${tip.y} L ${back.x + side.x} ${back.y + side.y} L ${back.x - side.x} ${back.y - side.y} Z`
}
