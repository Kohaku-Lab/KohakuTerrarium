/** How to go to what a part of a message points at: a function, or null while there is no way. */

import { computed, toValue } from "vue"

import { usePearlHost } from "@/features/canvas/cards/pearlHost"
import { pointedFile } from "@/features/canvas/pointing/fileReference"
import { pointedPearl } from "@/features/canvas/pointing/pointing"
import { useFileLinks } from "@/features/chat/markdown/fileLinks"

/** `part` and `tab`, the conversation it belongs to, are values, refs or getters. */
export function usePointedPlace(part, tab) {
  const host = usePearlHost()
  const openFile = useFileLinks()

  function toFile({ path, machine, place }) {
    const [line = null, last = null] = place?.lines || []
    return openFile && (() => openFile({ path, line, endLine: last, machine, place }))
  }

  function toPearl(said) {
    if (!host || !said) return null
    const creature = host.creatureOf(toValue(tab))
    const pearl = host.store.find(creature, said.id)
    if (!pearl) return null
    const version = pearl.versions.find((one) => one.number === said.number)
    return () => host.open(creature, said.id, version?.version_id || "")
  }

  return computed(() => {
    const file = pointedFile(toValue(part))
    return file ? toFile(file) : toPearl(pointedPearl(toValue(part)))
  })
}
