/** A right-angled line that keeps its way while the nodes it joins move. Pure. */

import { lineOf, turnsOf } from "@/features/graph/model/layout/route/free"
import { CLEAR, STUB } from "@/features/graph/model/layout/route/way"

/**
 * `points` led to its ends `from` and `to`, where they are now. A line with one
 * turn between two nodes that pass each other goes back between them, and the
 * other way around; `far` is how far a node went. Null for a line that has no such way.
 */
export function followed(points, from, to, far) {
  const turns = turnsOf(points)
  if (!turns) return null
  const last = turns.length - 1
  turns[0] = from.y
  turns[last] = to.y
  const [least, most] = [from.x + CLEAR, to.x - CLEAR]
  if (last === 2) {
    if (least <= most) turns[1] = Math.max(least, Math.min(most, turns[1]))
    else turns.splice(1, 1, from.x + STUB, (from.y + to.y) / 2, to.x - STUB)
    return lineOf(turns, from, to)
  }
  turns[1] = Math.max(least, turns[1])
  turns[last - 1] = Math.min(most, turns[last - 1])
  if (last === 4) {
    const [, x0, y, x1] = turns
    const on = (y - from.y) * (to.y - y) > 0
    const x = (x0 + x1) / 2
    if (on && x0 <= x1 && x1 - x0 <= 2 * far && x >= least && x <= most) turns.splice(1, 3, x)
  }
  return lineOf(turns, from, to)
}
