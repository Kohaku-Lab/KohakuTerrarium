/** Which of the lines under a point is meant. Pure. */

const CURVE_STEPS = 24
// Lines that lie this much farther than the nearest one count as lying on it.
const SAME = 2

const POINTS_OF = { M: 1, L: 1, Q: 2, C: 3 }

/** The point at `t` (0 to 1) of the curve that `points` control. */
function onCurve(points, t) {
  let row = points
  while (row.length > 1)
    row = row
      .slice(1)
      .map((b, i) => [row[i][0] + (b[0] - row[i][0]) * t, row[i][1] + (b[1] - row[i][1]) * t])
  return row[0]
}

/** The points of an SVG path of absolute M, L, Q and C, its curves in short stretches. */
function pointsOf(path) {
  const out = []
  for (const [, command, numbers] of path.matchAll(/([MLQC])([^A-Z]*)/g)) {
    const values = numbers
      .trim()
      .split(/[\s,]+/)
      .map(Number)
    const points = Array.from({ length: POINTS_OF[command] }, (_, i) =>
      values.slice(2 * i, 2 * i + 2),
    )
    if (points.length === 1) out.push(points[0])
    else {
      const all = [out.at(-1), ...points]
      for (let i = 1; i <= CURVE_STEPS; i++) out.push(onCurve(all, i / CURVE_STEPS))
    }
  }
  return out
}

function toStretch([x, y], [ax, ay], [bx, by]) {
  const [dx, dy] = [bx - ax, by - ay]
  const along = ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1)
  const t = Math.max(0, Math.min(1, along))
  return Math.hypot(x - ax - t * dx, y - ay - t * dy)
}

/** How far the point `{x, y}` is from the drawn `path`. */
export function distanceTo(path, { x, y }) {
  const points = pointsOf(path)
  return Math.min(...points.slice(1).map((b, i) => toStretch([x, y], points[i], b)))
}

/**
 * The id of the line meant at `point`, of the `lines` ({id, path}, first the
 * one on top): the nearest. Where several lie on each other it is the one
 * `step` after `selected`.
 */
export function lineNear(lines, point, selected = null, step = 1) {
  const far = lines.map((line) => distanceTo(line.path, point))
  const least = Math.min(...far)
  const there = lines.filter((_, i) => far[i] <= least + SAME)
  const at = there.findIndex((line) => line.id === selected)
  return there[at < 0 ? 0 : (at + step) % there.length].id
}
