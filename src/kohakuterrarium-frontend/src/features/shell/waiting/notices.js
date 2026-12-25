/** Notifies of questions in sessions this window does not follow; a followed one notifies itself. */

import { onScopeDispose, watch } from "vue"

import { raiseAttention } from "@/features/attention/store/attention"
import { useAttentionPrefs } from "@/features/attention/store/attentionPrefs"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { askOf, waitLine } from "@/features/shell/waiting/approval"
import { askedId } from "@/features/shell/waiting/model"
import { useWaiting } from "@/features/shell/waiting/useWaiting"
import { useSymbiontsStore } from "@/features/symbionts/store/symbionts"
import { hasDesktopHost } from "@/platform/desktop/hostBridge"
import { useI18n } from "@/platform/i18n/i18n"
import { feedHears, hearHidden, watchKind } from "@/platform/ws/serverChanges/feed"

// While the page is hidden nobody else reads the lists, which its title, its icon, the tray
// and the notifications go by: at the word of the server, and so often without it.
export const LOOK_MS = 30000
const LISTS = ["open_sessions", "symbionts"]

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
      const id = askedId(item)
      if (!id || seen.has(id)) continue
      seen.add(id)
      if ((item.symbiont ? !listed.has(host) : first) || item.scope) continue
      raiseAttention({
        kind: "waiting-input",
        scope: item.sessionId,
        tab: item.who,
        target: waiting.whereAsked(item),
        eventId: id,
        summary: summaryOf(item),
        open: () => waiting.openQuestion(id, item.sessionId),
      })
    }
    if (symbionts.loaded) listed.add(host)
  }

  watch([() => conversations.asked, () => symbionts.loaded, waiting.all], notice, {
    immediate: true,
  })

  /** Whether something outside the page shows what waits. */
  function isShown() {
    const told = state.notifyWaiting && state.systemNotifications
    return told || state.dynamicTitle || state.faviconBadge || hasDesktopHost()
  }
  // A phone lets a hidden page sleep; its notifications come from the server.
  const sleeps = () => !!window.matchMedia?.("(pointer: coarse)").matches && !hasDesktopHost()
  hearHidden(LISTS, () => isShown() && !sleeps())

  const read = {
    open_sessions: (told) => conversations.fetchAll({ force: told, told }),
    symbionts: () => symbionts.load(),
  }
  const look = (kind, told = false) => document.hidden && isShown() && void read[kind](told)
  const stops = LISTS.map((kind) =>
    watchKind(kind, {
      watching: (same) => same || look(kind),
      changed: () => look(kind, true),
      down: () => {},
    }),
  )
  const timer = setInterval(() => {
    for (const kind of LISTS) if (!feedHears(kind)) look(kind)
  }, LOOK_MS)
  onScopeDispose(() => {
    clearInterval(timer)
    hearHidden([], () => false)
    for (const stop of stops) stop()
  })
}
