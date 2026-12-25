/** The pearls named in a saved conversation: a card tells of each, and opens it by itself. */

import { reactive, watch } from "vue"

import { pearlTab } from "@/features/canvas/alone/pearlTab"
import { providePearlHost } from "@/features/canvas/cards/pearlHost"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { pearlKey } from "@/features/canvas/store/pearls"
import { widgetFromMessage } from "@/features/chat/widgets/widgetModel"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

/** The id of the pearl a message tells of, or "". */
function pearlOf(message) {
  if (message.role === "pearl") return message.pearlId
  if (message.role !== "widget" || widgetFromMessage(message).surface !== "canvas") return ""
  return message.eventId
}

/** Give the messages below the calling component the pearls of the saved session `session()`; `rows()` are those shown, of the creature `creature()`. */
export function provideSavedPearls({ session, creature, rows }) {
  // The pearl of each key; null for one that was deleted.
  const known = reactive({})
  const asked = new Set()

  async function read(name, pearlId) {
    const key = pearlKey(name, pearlId)
    if (asked.has(key)) return
    asked.add(key)
    const scope = { session: session(), creature: name, pearl: pearlId }
    try {
      const { pearl } = await pearlsAPI.saved(scope)
      known[key] = { ...pearl, key, creature: name, scope, latest: pearl.versions.at(-1) }
    } catch (error) {
      if (error.response?.status === 404) known[key] = null
      else asked.delete(key)
    }
  }
  watch(
    () => [creature(), ...new Set(rows().map(pearlOf).filter(Boolean))],
    ([name, ...ids]) => ids.forEach((id) => read(name, id)),
    { immediate: true },
  )

  providePearlHost({
    store: {
      find: (name, pearlId) => known[pearlKey(name, pearlId)] || null,
      isDeleted: (name, pearlId) => known[pearlKey(name, pearlId)] === null,
    },
    creatureOf: (tab) => tab || creature(),
    open: (name, pearlId) => {
      const title = known[pearlKey(name, pearlId)]?.latest.title
      useTabsStore().openTab(
        pearlTab({ session: session(), creature: name, pearl: pearlId, title }),
      )
    },
  })
}
