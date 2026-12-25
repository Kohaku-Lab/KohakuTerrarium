/** Notifies of questions in sessions this window does not follow; a followed one notifies itself. */

import { onScopeDispose, watch } from "vue"

import { raiseAttention } from "@/features/attention/store/attention"
import { useAttentionPrefs } from "@/features/attention/store/attentionPrefs"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { askOf, waitLine } from "@/features/shell/waiting/approval"
import { useWaiting } from "@/features/shell/waiting/useWaiting"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { hasDesktopHost } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"

// While the page is hidden nobody else reads the list.
export const LOOK_MS = 30000

const idOf = (item) => (item.message ? item.key : item.asked?.id)

export function useWaitingNotices() {
  const conversations = useConversationsStore()
  const symbionts = useSymbiontsStore()
  const { t } = useI18n()
  const { state } = useAttentionPrefs()
  const waiting = useWaiting()
  // Server → the questions this window knows; those of its first list are no news.
  const known = new Map()
  // The list of the agents outside comes by itself: the servers it has come from.
  const listed = new Set()

  function targetOf({ sessionId, who }) {
    const session = waiting.sessionName(sessionId)
    return session && session !== who ? `${session} · ${who}` : who
  }

  function summaryOf(item) {
    const { tool, text } = askOf(item) || {}
    return tool || text ? waitLine(item, item.who, t) : ""
  }

  function notice() {
    if (!conversations.asked) return
    const host = conversations._hostScope
    const first = !known.has(host)
    if (first) known.set(host, new Set())
    const seen = known.get(host)
    for (const item of waiting.all.value) {
      const id = idOf(item)
      if (!id || seen.has(id)) continue
      seen.add(id)
      if ((item.symbiont ? !listed.has(host) : first) || item.scope) continue
      raiseAttention({
        kind: "waiting-input",
        scope: item.sessionId,
        tab: item.who,
        target: targetOf(item),
        eventId: id,
        summary: summaryOf(item),
        open: () => waiting.show(item),
      })
    }
    if (symbionts.loaded) listed.add(host)
  }

  watch([() => conversations.asked, () => symbionts.loaded, waiting.all], notice, {
    immediate: true,
  })

  const timer = setInterval(() => {
    const told = state.notifyWaiting && (state.systemNotifications || hasDesktopHost())
    if (!document.hidden || !told) return
    void conversations.fetchAll()
    void symbionts.load()
  }, LOOK_MS)
  onScopeDispose(() => clearInterval(timer))
}
