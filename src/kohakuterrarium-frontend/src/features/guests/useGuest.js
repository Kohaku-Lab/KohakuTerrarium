/** What the server knows of the outside agent `guestId` of a session, read again while shown. */

import { onBeforeUnmount, onMounted, ref, watch } from "vue"

import { guestsAPI } from "@/features/guests/guestsApi"
import { createVisibilityInterval } from "@/platform/time/visibilityInterval"

const LOOK_MS = 5000

/** `sessionId` and `guestId` are getters; without a guest nothing is asked. `row` is one of the `guests` of `guestsAPI.list`. */
export function useGuest(sessionId, guestId) {
  const row = ref(null)

  async function look() {
    const id = guestId()
    if (!id) return
    const { guests } = await guestsAPI.list(sessionId()).catch(() => ({ guests: null }))
    if (guests && id === guestId())
      row.value = guests.find((guest) => guest.guest_id === id) || null
  }

  const timer = createVisibilityInterval(look, LOOK_MS, { immediate: true })
  onMounted(timer.start)
  onBeforeUnmount(() => timer.stop())
  watch(guestId, () => {
    row.value = null
    look()
  })
  return { row, look }
}
