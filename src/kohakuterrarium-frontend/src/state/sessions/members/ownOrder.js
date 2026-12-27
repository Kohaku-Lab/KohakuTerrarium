/** The order the user gave the creatures ("creatures") and channels ("channels") of a session. */

import { terrariumAPI } from "@/platform/api/api"
import { useSessionRenameStore } from "@/state/sessions/names/sessionRename"

// What was arranged here and no answer of the server has yet, by session and kind.
const sent = shallowReactive({})
const placeOf = (instance, kind) => `${instance?.id} ${kind}`

let last = Promise.resolve()

/** `rows` as the user arranged them; those without a place stand behind, in the order they have. */
export function inOwnOrder(instance, kind, rows, idOf) {
  const order = sent[placeOf(instance, kind)] || instance?.order?.[kind] || []
  if (!order.length) return rows
  const place = new Map(order.map((id, at) => [id, at]))
  const at = (row) => place.get(idOf(row)) ?? order.length
  return [...rows].sort((a, b) => at(a) - at(b))
}

/** Whether the lists of a session can be arranged: it runs, on a server that keeps an order. */
export function canArrange(instance) {
  const { order, status, state, is_live: isLive } = instance || {}
  return !!order && status !== "away" && state !== "paused" && isLive !== false
}

/** Shows `ids` as the order at once and keeps it with the session; `refresh` reads the session again. */
export async function arrange(instance, kind, ids, refresh) {
  const place = placeOf(instance, kind)
  sent[place] = ids
  const kept = last.catch(() => {}).then(() => terrariumAPI.arrange(instance.id, { [kind]: ids }))
  last = kept
  try {
    await kept
    if (sent[place] !== ids) return
    // A session that is being read just now still has the order of before.
    ++useSessionRenameStore().generation
    await refresh()
  } finally {
    if (sent[place] === ids) delete sent[place]
  }
}
