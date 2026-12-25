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

/** One of KT's own for an id whose look is gone, always the same one. */
function standIn(id) {
  const given = allLooks().filter((look) => look.given !== false)
  let sum = 0
  for (const sign of id) sum = (sum * 31 + sign.codePointAt(0)) >>> 0
  return given[sum % given.length] || null
}

/** A look by its id, null when there is none or it is still coming; reactive. */
export function lookOf(id) {
  if (!id) return null
  if (!isMade(id)) return own()?.get(id) || null
  return made()?.madeLook(id) || (looksReady(id) ? standIn(id) : null)
}

/** Every look of KT, in the order of their ids; reactive. */
export const allLooks = () => [...(own()?.values() || [])]

/** What a look is called in `locale`. */
export const lookName = (look, locale) =>
  typeof look.name === "string" ? look.name : look.name[locale] || look.name.en
