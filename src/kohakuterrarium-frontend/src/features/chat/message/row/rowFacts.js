import { computed } from "vue"

import { inboundOf } from "@/features/chat/store/inbound/inboundGroups.js"

const SOME = [null]

function read(message) {
  return {
    id: message?.id ?? message?.eventId ?? message?.clientId,
    inbound: !!inboundOf(message),
    role: message?.role,
    injectedMidTurn: !!message?.injectedMidTurn,
    isResponse: !!message?.isResponse,
    turnIndex: message?.turnIndex,
    parts: message?.parts?.length > 0 ? SOME : null,
  }
}

const same = (one, other) => Object.keys(other).every((name) => one[name] === other[name])

/**
 * `factsOf(message)`: what a list asks of every row at each drawing, as a plain object that
 * `endsAnswer` and `inboundRuns` read like the row. Who draws is told only when one of them changes.
 */
export function rowFacts() {
  const known = new WeakMap()
  return (message) => {
    if (!message || typeof message !== "object") return read(message)
    let facts = known.get(message)
    if (!facts) {
      facts = computed((before) => {
        const now = read(message)
        return before && same(before, now) ? before : now
      })
      known.set(message, facts)
    }
    return facts.value
  }
}
