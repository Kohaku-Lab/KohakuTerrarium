import { computed } from "vue"

const timeOf = (moment) => Date.parse(moment || "") || Number(moment) || 0

/**
 * The sessions of `list()`, the one used last first, by `usedAt(session)`. The order is
 * taken when a session first appears and kept while the page is open, so that no row
 * moves under a finger; one that starts meanwhile stands on top.
 */
export function useUsedOrder(list, usedAt) {
  let order = []
  return computed(() => {
    const sessions = list()
    const known = new Set(order)
    const added = sessions.filter((s) => !known.has(s.id))
    if (added.length) {
      const used = new Map(added.map((s) => [s.id, timeOf(usedAt(s))]))
      added.sort((a, b) => used.get(b.id) - used.get(a.id))
      order = [...added.map((s) => s.id), ...order]
    }
    const places = new Map(order.map((id, i) => [id, i]))
    return [...sessions].sort((a, b) => places.get(a.id) - places.get(b.id))
  })
}
