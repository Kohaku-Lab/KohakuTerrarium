/**
 * What a layout with a canvas gives the chat's pearl cards: `{store, creatureOf(tab),
 * open(creature, pearlId, versionId), errorsOf(tab(), pearlId, digest()),
 * draftKey(creature), isShown(key), show(key), canReturn(creature, pearlId),
 * bringBack(creature, pearlId)}`; the last two are about a deleted one. Without a host,
 * pearl versions draw no card.
 */

import { inject, provide } from "vue"

const PEARL_HOST_KEY = Symbol("kt-pearls")

export function providePearlHost(host) {
  provide(PEARL_HOST_KEY, host)
}

export function usePearlHost() {
  return inject(PEARL_HOST_KEY, null)
}
