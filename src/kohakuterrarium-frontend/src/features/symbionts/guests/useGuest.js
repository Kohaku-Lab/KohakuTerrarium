/** What the server knows of the outside agent `guestId` of a session, followed while shown. */

import { onBeforeUnmount, onMounted, ref, watch } from "vue"

import { guestsAPI } from "@/features/symbionts/guests/guestsApi"
import { createChangePoller, guestsKind } from "@/platform/ws/serverChanges/poller"

const LOOK_MS = 5000

/** `sessionId` and `guestId` are getters; without a guest nothing is asked. `row` is one of the `guests` of `guestsAPI.list`. */
export function useGuest(sessionId, guestId) {
  const row = ref(null)

  async function look() {
    const id = guestId()
    if (!id) return undefined
    const { guests } = await guestsAPI.list(sessionId()).catch(() => ({ guests: null }))
    if (guests && id === guestId())
      row.value = guests.find((guest) => guest.guest_id === id) || null
    return Boolean(guests)
  }

  const kind = () => (guestId() ? guestsKind(sessionId()) : "")
  const poller = createChangePoller(kind, look, LOOK_MS, { immediate: true })
  onMounted(poller.start)
  onBeforeUnmount(() => poller.stop())
  watch(guestId, () => {
    row.value = null
    look()
  })
  return { row, look }
}
