/** Giving another person of this server a copy: opens the dialog that asks whom. */

import { useGivenStore } from "@/features/accounts/giving/given"
import { givenAPI } from "@/features/accounts/giving/givenApi"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"

/** Whether there are other people here to give something to. */
export const canGive = () => useGivenStore().possible

/** Give a copy of the saved session `name`, as it is when the user has chosen. */
export function giveSession(title, name) {
  useGivenStore().ask({
    kind: "session",
    title,
    look: () => givenAPI.lookAtSession(name),
    give: (to) => givenAPI.giveSession(name, to),
  })
}

/** Give a copy of the newest version of a pearl; `find()` is its saved `{session, creature, pearl}`. */
export function givePearl(title, find) {
  useGivenStore().ask({
    kind: "pearl",
    title,
    look: async () => pearlsAPI.lookBeforeGiving(await find()),
    give: async (to) => pearlsAPI.give(await find(), to),
  })
}
