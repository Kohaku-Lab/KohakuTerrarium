/**
 * A right-angled line on its way from one course to another: right-angled all
 * the while, its ends at the ports. Pure.
 */

import { lineOf, turnsOf } from "@/features/graph/model/layout/route/free"
import { turn } from "@/features/graph/model/layout/route/way"

/** The largest distance between two rows or columns of the same rank. */
const farthest = (a, b) => Math.max(...a.map((v, i) => Math.abs(v - b[i])))

/** `turns` with two more that make no bend, put where they lie nearest to the longer `like`. */
function withPair(turns, like, ends) {
  let best = null
  for (let i = 0; i < turns.length; i++) {
    const beside = [turns[i - 1] ?? ends[0], turns[i + 1] ?? ends[1]]
    const at = Math.max(Math.min(...beside), Math.min(Math.max(...beside), like[i + 1]))
    const out = [...turns.slice(0, i + 1), at, ...turns.slice(i)]
    const rest = like.slice(like.length - (turns.length - i))
    const far = farthest(
      [...out.slice(0, i + 2), ...turns.slice(i)],
      [...like.slice(0, i + 2), ...rest],
    )
    if (!best || far < best.far) best = { far, out }
  }
  return best.out
}

/** Two lines as rows and columns of the same number. */
function alike(a, b, ends) {
  while (a.length < b.length) a = withPair(a, b, ends.a)
  while (b.length < a.length) b = withPair(b, a, ends.b)
  return [a, b]
}

/**
 * How `before` becomes `now`: {far, at}, with the largest way a stretch has to
 * go and `at(t)` the points at the time `t` from 0 to 1. Null for lines that
 * have no such way between them.
 */
export function glideOf(before, now, direction) {
  const down = direction === "down"
  const [old, own] = down ? [before.map(turn), now.map(turn)] : [before, now]
  const [from, to] = [own[0], own[own.length - 1]]
  const [a, b] = [turnsOf(old), turnsOf(own)]
  if (!a || !b) return null
  const [start, end] = alike(a, b, {
    a: [old[0].x, old[old.length - 1].x],
    b: [from.x, to.x],
  })
  start[0] = end[0]
  start[start.length - 1] = end[end.length - 1]
  return {
    far: farthest(start, end),
    at(t) {
      const points = lineOf(
        start.map((v, i) => v + (end[i] - v) * t),
        from,
        to,
      )
      return down ? points.map(turn) : points
    },
  }
}
