/** The creature that shall become two; `BudDialog.vue` asks how. */

import { shallowRef } from "vue"

/** `{sessionId, id, name, turn, branch, answer, then}`, or null. */
export const budAsked = shallowRef(null)

/** Whether a creature can be asked: KT has its conversation, and its machine is there. */
export const canBecomeTwo = (creature) =>
  !!creature &&
  creature.capabilities?.become_two !== false &&
  !creature.guest &&
  !creature.notBack &&
  creature.status !== "away"

/**
 * Asks how `creature` shall become two. The bud knows everything up to now, or up to the
 * `answer` of `turn` (in its version `branch`). `then` gets the new creature.
 */
export function askForBud(sessionId, creature, { turn, branch, answer = "", then } = {}) {
  const id = creature.creature_id || creature.id
  budAsked.value = { sessionId, id, name: creature.name, turn, branch, answer, then }
}
