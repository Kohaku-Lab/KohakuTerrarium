/**
 * When a figure notices the pointer: once per visit, after it has stayed on her
 * for a moment. A visit ends when the pointer leaves her box.
 */

const STAYS_MS = 150

export function createVisit() {
  let since = null
  let met = false
  let seen = 0
  return {
    /** Whether anything can have changed since the last look, at a pointer that has moved `moves` times. */
    open: (moves) => moves !== seen || (since !== null && !met),

    /** `near`: whether the pointer is in her box; `on()` says whether on her. True at the moment she notices it. */
    look(now, moves, near, on) {
      const moved = moves !== seen
      seen = moves
      if (!near) met = false
      else if (met) return false
      if (met || !on()) {
        since = null
        return false
      }
      // She may have come up under a pointer that rests.
      if (since === null && !moved) return false
      since ??= now
      met = now - since >= STAYS_MS
      if (met) since = null
      return met
    },
  }
}
