/** Shapes of a line between two ports, and the heads it ends in. Pure. */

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

/** A curve that leaves `a` to the right and enters `b` from the left. */
export function curvedPath(a, b) {
  const bow = Math.max(LEAST_BOW, Math.abs(b.x - a.x) * BOW)
  return {
    path: `M ${a.x} ${a.y} C ${a.x + bow} ${a.y} ${b.x - bow} ${b.y} ${b.x} ${b.y}`,
    labelX: (a.x + b.x) / 2,
    labelY: (a.y + b.y) / 2,
    entering: { x: 1, y: 0 },
    leaving: { x: -1, y: 0 },
  }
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
