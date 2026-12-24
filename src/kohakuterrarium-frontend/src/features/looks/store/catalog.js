/** The looks there are. They come after the first screen, so nothing of them delays it. */

import { shallowRef } from "vue"

/** How the ids of looks begin that an account has made itself. */
const MADE = "own-"
const isMade = (id) => id.startsWith(MADE)

function late(load) {
  const here = shallowRef(null)
  let coming = null
  return () => {
    if (!here.value)
      coming ??= load().then(
        (found) => (here.value = found),
        () => (coming = null),
      )
    return here.value
  }
}
const own = late(async () => (await import("@/features/looks/store/ownLooks")).ownLooks)
const made = late(() => import("@/features/looks/store/madeLooks"))

/** Whether it is known by now if there is a look `id`. */
export const looksReady = (id) => (isMade(id) ? !!made()?.madeReady() : !!own())

/** A look by its id, null when there is none or it is still coming; reactive. */
export function lookOf(id) {
  if (!id) return null
  return (isMade(id) ? made()?.madeLook(id) : own()?.get(id)) || null
}

/** Every look of KT, in the order of their ids; reactive. */
export const allLooks = () => [...(own()?.values() || [])]

/** What a look is called in `locale`. */
export const lookName = (look, locale) =>
  typeof look.name === "string" ? look.name : look.name[locale] || look.name.en
