/**
 * The way of a line between two boxes `{ l, r, t, b, x, y }` of a team, right-angled with round
 * corners, that passes beside what stands between them.
 */

const ROUND = 12
const HEAD = 7
const START = 5
/** From a box to the line that passes beside or below it. */
const BESIDE = 14
/** From the line that comes from above to the box below it. */
const ABOVE = 20
/** Lines to the same side of a box, one that comes and one that goes. */
const APART = 12
/** Boxes that close under each other have nothing between them. */
const CLOSE = 90
/** So little is no step but the same height. */
const LEVEL = 8

const toward = ([x, y], [u, v], by) => [x + Math.sign(u - x) * by, y + Math.sign(v - y) * by]
const far = ([x, y], [u, v]) => Math.abs(u - x) + Math.abs(v - y)

/** The line through `points`, with a dot at the first and an arrow at the last: `{ id, on, path, dot, head }`. */
function drawn({ id, on }, points) {
  const stops = points.filter((one, at) => !at || far(one, points[at - 1]) > 0)
  const end = stops.at(-1)
  const dot = toward(stops[0], stops[1], START)
  const line = [dot, ...stops.slice(1, -1), toward(end, stops.at(-2), HEAD)]
  let path = `M${line[0].join(" ")}`
  for (let at = 1; at < line.length - 1; at++) {
    const [before, corner, after] = line.slice(at - 1, at + 2)
    const round = Math.min(ROUND, far(before, corner) / 2, far(corner, after) / 2)
    path += `L${toward(corner, before, round).join(" ")}Q${corner.join(" ")} ${toward(corner, after, round).join(" ")}`
  }
  path += `L${line.at(-1).join(" ")}`
  const [dx, dy] = [0, 1].map((axis) => Math.sign(end[axis] - stops.at(-2)[axis]))
  const head = dx ? `l${-9 * dx} -5v10z` : `l-5 ${-9 * dy}h10z`
  return { id, on, path, dot, head: `M${end.join(" ")}${head}` }
}

/** Out of `a` to the right and into `b` from the left, or the other way round when `b` stands left of it. */
function across(a, b, down = 0) {
  const right = b.x > a.x
  const [x, u] = right ? [a.r + 2, b.l - 3] : [a.l - 2, b.r + 3]
  const m = Math.round((x + u) / 2) - down
  const [y, v] = [a.y + down, b.y + down]
  if (Math.abs(v - y) < LEVEL)
    return [
      [x, v],
      [u, v],
    ]
  return [
    [x, y],
    [m, y],
    [m, v],
    [u, v],
  ]
}

/** Down from `a` to `b`; past others along the `middle`, between the columns. */
function down(a, b, middle) {
  const [y, v] = [a.b + 2, b.t - 3]
  if (Math.abs(a.x - b.x) < LEVEL && v - y < CLOSE)
    return [
      [b.x, y],
      [b.x, v],
    ]
  if (v - y < CLOSE) {
    const m = Math.max(v - ABOVE, y + START)
    return [
      [a.x, y],
      [a.x, m],
      [b.x, m],
      [b.x, v],
    ]
  }
  return [
    [a.x, y],
    [a.x, y + BESIDE],
    [middle, y + BESIDE],
    [middle, v - ABOVE],
    [b.x, v - ABOVE],
    [b.x, v],
  ]
}

/** Out of the right side of `a` and back into that of `b`. */
function beside(a, b) {
  const x = Math.max(a.r, b.r) + BESIDE
  return [
    [a.r + 2, a.y],
    [x, a.y],
    [x, b.y],
    [b.r + 3, b.y],
  ]
}

/** From below `a` to below `b`. */
function below(a, b) {
  const y = Math.max(a.b, b.b) + BESIDE + 8
  return [
    [a.x, a.b + 2],
    [a.x, y],
    [b.x, y],
    [b.x, b.b + 3],
  ]
}

function pointsOf({ a, b, middle, stacked, back }) {
  const under = b.t >= a.b
  // Whoever only writes in a channel leads back the way that others are led to.
  if (back && stacked)
    return down(b, a, middle)
      .map(([x, y]) => [x + APART, y])
      .reverse()
  if (back) return across(a, b, APART)
  if (stacked && under) return down(a, b, middle)
  if (b.l > a.r) return across(a, b)
  if (b.r < a.l) return stacked ? across(a, b) : below(a, b)
  return under && b.t - a.b < CLOSE ? down(a, b, middle) : beside(a, b)
}

/**
 * The line from the box `a` to `b`. `stacked` when all stand under each other, with the `middle`
 * between their two columns; `back` for one from a member to a channel.
 */
export const route = ({ id, on = false, ...way }) => drawn({ id, on }, pointsOf(way))
