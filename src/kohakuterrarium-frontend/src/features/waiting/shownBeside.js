/** The sessions whose conversation a page that is no session tab shows, such as Studio. */

import { onBeforeUnmount, reactive, watch } from "vue"

const shown = reactive(new Map())

/** The component shows the conversation of `sessionId` while `visible` (a ref) is true. */
export function useShowsSession(sessionId, visible) {
  const me = Symbol(sessionId)
  watch(visible, (now) => (now ? shown.set(me, sessionId) : shown.delete(me)), { immediate: true })
  onBeforeUnmount(() => shown.delete(me))
}

export const isShownBeside = (sessionId) => [...shown.values()].includes(sessionId)
