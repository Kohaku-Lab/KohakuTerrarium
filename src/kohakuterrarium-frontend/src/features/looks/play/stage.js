/**
 * How many of a crowd move at once; the others stand still and take their turn.
 * One that calls the user moves at once; whoever ends a loop next stops for it.
 */

const HOLD_MS = 10_000

export function createStage(places) {
  // Who moves, as `{since, calls}`.
  const moving = new Map()
  const waiting = new Set()
  const callers = () => [...moving.values()].filter(({ calls }) => calls).length

  /** Whether `who` keeps its place or finds one. */
  function finds(who, calls, now) {
    const own = moving.get(who)
    if (calls) return !!own || callers() < places
    if (own) return moving.size <= places && (!waiting.size || now - own.since < HOLD_MS)
    return moving.size < places && waiting.values().next().value === who
  }

  return {
    /** Whether `who` may play its next loop. */
    may(who, calls = false) {
      const now = performance.now()
      if (!moving.has(who)) waiting.add(who)
      const free = finds(who, calls, now)
      if (free) {
        waiting.delete(who)
        moving.set(who, { since: moving.get(who)?.since ?? now, calls })
      } else {
        moving.delete(who)
        waiting.add(who)
      }
      return free
    },
    leave(who) {
      moving.delete(who)
      waiting.delete(who)
    },
  }
}
