/** The looks there are. They come after the first screen, so nothing of them delays it. */

import { shallowRef } from "vue"

const looks = shallowRef(null)
let coming = null

function load() {
  coming ??= import("@/features/looks/store/ownLooks").then(
    ({ ownLooks }) => (looks.value = ownLooks),
    () => (coming = null),
  )
}

/** Whether the looks are here; asking for one fetches them. */
export const looksReady = () => !!looks.value

/** A look by its id, null when there is none or it is still coming; reactive. */
export function lookOf(id) {
  if (!id) return null
  load()
  return looks.value?.get(id) || null
}

/** Every look, in the order of their ids; reactive. */
export function allLooks() {
  load()
  return looks.value ? [...looks.value.values()] : []
}

/** What a look is called in `locale`. */
export const lookName = (look, locale) =>
  typeof look.name === "string" ? look.name : look.name[locale] || look.name.en
