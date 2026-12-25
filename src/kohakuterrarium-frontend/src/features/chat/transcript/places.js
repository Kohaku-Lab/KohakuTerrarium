/** What a drawn row may ask of the whole conversation without being drawn again for every change of it. */

import { computed, toRaw } from "vue"

/** `read(message)`, whose reader is told only when the answer for that message changes. */
export function perMessage(read) {
  const known = new WeakMap()
  return (message) => {
    let one = known.get(message)
    if (!one) known.set(message, (one = computed(() => read(message))))
    return one.value
  }
}

/** `placeOf(message)`: where it stands in the list `messages` now, -1 when it is not there. */
export function placesIn(messages) {
  const places = computed(
    () => new Map((messages.value || []).map((message, index) => [toRaw(message), index])),
  )
  return (message) => places.value.get(toRaw(message)) ?? -1
}
