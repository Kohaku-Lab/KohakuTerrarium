/** Notifies of questions in sessions this window does not follow; a followed one notifies itself. */

import { onScopeDispose, watch } from "vue"

import { raiseAttention } from "@/features/attention/store/attention"
import { useAttentionPrefs } from "@/features/attention/store/attentionPrefs"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useWaiting } from "@/features/shell/waiting/useWaiting"
import { hasDesktopHost } from "@/platform/desktop/hostBridge"

// While the page is hidden nobody else reads the list.
export const LOOK_MS = 30000

const idOf = (item) => (item.message ? item.key : item.asked?.id)

export function useWaitingNotices() {
  const conversations = useConversationsStore()
  const { state } = useAttentionPrefs()
  const waiting = useWaiting()
  // Server → the questions this window knows; those of its first list are no news.
  const known = new Map()

  function targetOf({ sessionId, who }) {
    const session = waiting.sessionName(sessionId)
    return session && session !== who ? `${session} · ${who}` : who
  }

  function notice() {
    if (!conversations.asked) return
    const host = conversations._hostScope
    const first = !known.has(host)
    if (first) known.set(host, new Set())
    const seen = known.get(host)
    for (const item of waiting.items.value) {
      const id = idOf(item)
      if (!id || seen.has(id)) continue
      seen.add(id)
      if (first || item.scope) continue
      raiseAttention({
        kind: "waiting-input",
        scope: item.sessionId,
        tab: item.who,
        target: targetOf(item),
        eventId: id,
        summary: item.asked.text,
        open: () => waiting.show(item),
      })
    }
  }

  watch([() => conversations.asked, waiting.items], notice, { immediate: true })

  const timer = setInterval(() => {
    const told = state.notifyWaiting && (state.systemNotifications || hasDesktopHost())
    if (document.hidden && told) void conversations.fetchAll()
  }, LOOK_MS)
  onScopeDispose(() => clearInterval(timer))
}
