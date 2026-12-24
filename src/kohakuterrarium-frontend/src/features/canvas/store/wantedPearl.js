/** The pearl a session shows as soon as its canvas is ready, by session id. */

import { defineStore } from "pinia"
import { ref } from "vue"

export const useWantedPearl = defineStore("wantedPearl", () => {
  const bySession = ref({})

  /** Show the pearl `{pearlId, creature}` in `session`; `null` forgets the wish. */
  function want(session, pearl) {
    const { [session]: _, ...others } = bySession.value
    bySession.value = pearl ? { ...others, [session]: pearl } : others
  }

  /** The session `from` goes on as `to`, and so does its wish. */
  function move(from, to) {
    const pearl = bySession.value[from]
    if (!pearl) return
    want(from, null)
    want(to, pearl)
  }

  return { bySession, want, move }
})
