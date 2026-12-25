/**
 * The small endless animations (a ring that turns, a line that breathes) change 30 times a second.
 * Here all of them change at the same moments, the beats, so that the window is drawn anew once for
 * all of them and not once for each.
 */

export const BEAT_MS = 1000 / 30

/** The beat at or before `at`, on the clock of `performance.now()` and of the animations. */
export const beatBefore = (at) => Math.floor(at / BEAT_MS) * BEAT_MS
/** The first beat at or after `at`. */
export const beatAfter = (at) => Math.ceil(at / BEAT_MS - 1e-6) * BEAT_MS

function fallIn({ target, pseudoElement }) {
  for (const one of target.getAnimations?.({ subtree: !!pseudoElement }) || []) {
    if (one.startTime === null || one.effect?.getTiming().iterations !== Infinity) continue
    const at = beatBefore(one.startTime)
    if (at !== one.startTime) one.startTime = at
  }
}

/** Has each endless animation of the page begin on a beat. */
export const installInStep = () => document.addEventListener("animationstart", fallIn, true)
