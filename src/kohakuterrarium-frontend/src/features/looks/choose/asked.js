/** The creature whose look the user is choosing; `CreatureLook.vue` shows the choice. */

import { shallowRef } from "vue"

import { looksShown } from "@/features/looks/store/shown"

/** `{ sessionId, id, name, look }` of a running creature, or null. */
export const lookAsked = shallowRef(null)

/** Whether a creature has a look to change: none while pictures are off, nor a guest or one of an older server; reactive. */
export const hasLook = (creature) =>
  looksShown.value && !!creature?.look && creature.status !== "away"

export function askForLook(sessionId, creature) {
  const { name, look } = creature
  lookAsked.value = { sessionId, id: creature.creature_id || creature.id, name, look }
}
