/**
 * Floating-edge geometry: an edge leaves and enters a node where the line
 * toward the other end crosses the node's border, so edges never loop
 * around a node to reach a fixed port. Pure.
 */

const GAP = 3
/** How far a bow keeps off other nodes, in which steps it is looked for, and how far out. */
const CLEAR = 10
const STEP = 40
const MOST_BEND = 640
const SAMPLES = 40

/** Absolute box of a Vue Flow graph node. */
export function nodeBox(node) {
  const p = node?.computedPosition || node?.position || { x: 0, y: 0 }
  const d = node?.dimensions || { width: 0, height: 0 }
  return { x: p.x, y: p.y, width: d.width, height: d.height }
}

function center(box) {
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 }
}

/** Point where the ray from the box centre toward `toward` leaves the box (plus a small gap). */
export function borderPoint(box, toward) {
  const c = center(box)
  const dx = toward.x - c.x
  const dy = toward.y - c.y
  if (dx === 0 && dy === 0) return c
  const hw = box.width / 2 + GAP
  const hh = box.height / 2 + GAP
  const scale = Math.min(
    dx === 0 ? Infinity : hw / Math.abs(dx),
    dy === 0 ? Infinity : hh / Math.abs(dy),
  )
  return { x: c.x + dx * scale, y: c.y + dy * scale }
}

/** Middle of the bow `bend` between two boxes, and the point it is drawn towards. */
function bowOf(source, target, bend) {
  const sc = center(source)
  const tc = center(target)
  const len = Math.hypot(tc.x - sc.x, tc.y - sc.y) || 1
  const nx = -(tc.y - sc.y) / len
  const ny = (tc.x - sc.x) / len
  const at = (by) => ({ x: (sc.x + tc.x) / 2 + nx * by, y: (sc.y + tc.y) / 2 + ny * by })
  const control = at(bend * 2)
  return {
    control,
    s: borderPoint(source, bend ? control : tc),
    t: borderPoint(target, bend ? control : sc),
  }
}

/** The least `bend` with which the line between two boxes keeps off the `others`; 0 when none does. */
export function bendAround(source, target, others) {
  const meets = (bend) => {
    const { control, s, t } = bowOf(source, target, bend)
    return Array.from({ length: SAMPLES - 1 }, (_, i) => (i + 1) / SAMPLES).some((k) => {
      const on = (axis) =>
        (1 - k) ** 2 * s[axis] + 2 * k * (1 - k) * control[axis] + k ** 2 * t[axis]
      const [x, y] = [on("x"), on("y")]
      return others.some(
        (b) =>
          x > b.x - CLEAR &&
          x < b.x + b.width + CLEAR &&
          y > b.y - CLEAR &&
          y < b.y + b.height + CLEAR,
      )
    })
  }
  const bends = Array.from({ length: MOST_BEND / STEP }, (_, i) => (i + 1) * STEP)
  return [0, ...bends.flatMap((bend) => [bend, -bend])].find((bend) => !meets(bend)) ?? 0
}

/**
 * SVG path between two boxes. `bend` (px) bows the edge sideways so a pair
 * of opposite edges between the same nodes do not overlap.
 */
export function floatingPath(source, target, bend = 0) {
  const { control, s, t } = bowOf(source, target, bend)
  if (!bend) {
    return {
      path: `M ${s.x} ${s.y} L ${t.x} ${t.y}`,
      labelX: (s.x + t.x) / 2,
      labelY: (s.y + t.y) / 2,
    }
  }
  const labelX = 0.25 * s.x + 0.5 * control.x + 0.25 * t.x
  const labelY = 0.25 * s.y + 0.5 * control.y + 0.25 * t.y
  return { path: `M ${s.x} ${s.y} Q ${control.x} ${control.y} ${t.x} ${t.y}`, labelX, labelY }
}
