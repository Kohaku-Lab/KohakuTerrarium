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

  return { bySession, want }
})
