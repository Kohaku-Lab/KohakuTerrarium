/**
 * Notifies of questions in sessions this window does not follow. A followed one does that itself,
 * but for a question that came with its history, after the connection was away.
 */

import { onScopeDispose, watch } from "vue"

import {
  answersTo,
  raiseAttention,
  subscribeAttentionEdges,
} from "@/features/attention/store/attention"
import { useAttentionPrefs } from "@/features/attention/store/attentionPrefs"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { askOf, waitLine } from "@/features/shell/waiting/approval"
import { askedId } from "@/features/shell/waiting/model"
import { cutOffKey } from "@/features/shell/waiting/shownWho"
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
  // The sessions followed at the last look: what one opened since then asks is no news.
  let followed = {}
  const stopEdges = subscribeAttentionEdges(({ kind, eventId }) => {
    if (kind === "waiting-input") known.get(conversations._hostScope)?.add(eventId)
  })

  function summaryOf(item) {
    const { tool, text } = askOf(item) || {}
    return tool || text ? waitLine(item, item.who, t) : ""
  }

  /** The words for what a restart cut off, however many sessions it was; {} for a question. */
  function wordsOf({ cutOff, asked, ...item }) {
    if (!cutOff) return { summary: summaryOf({ asked, ...item }) }
    const n = waiting.all.value.filter((one) => askedId(one) === asked.id).length
    const target = waiting.whereAsked({ cutOff, ...item })
    return {
      summary: t(cutOffKey({ cutOff }, "line")),
      body:
        n > 1
          ? t(cutOffKey({ cutOff }, "toldMany"), { n })
          : t(cutOffKey({ cutOff }, "told"), { target }),
    }
  }

  function notice() {
    if (!conversations.asked) return
    const host = conversations._hostScope
    const first = !known.has(host)
    if (first) known.set(host, new Set())
    const seen = known.get(host)
    for (const item of waiting.all.value) {
      const id = askedId(item)
      // Of a followed session what is asked is known a moment later.
      if (!id || seen.has(id) || (item.scope && !item.message)) continue
      seen.add(id)
      if (item.symbiont ? !listed.has(host) : first) continue
      if (item.scope && !(item.scope in followed)) continue
      const { uiEventType: type, payload } = item.message || {}
      raiseAttention({
        ...(item.scope ? answersTo({ type, payload }) : {}),
        kind: "waiting-input",
        scope: item.scope || item.sessionId,
        tab: item.scope ? item.tab : item.who,
        target: waiting.whereAsked(item),
        eventId: id,
        ...wordsOf(item),
        open: () => waiting.openQuestion(id, item.sessionId),
      })
    }
    if (symbionts.loaded) listed.add(host)
    followed = waiting.finished.value
  }

  watch(
    [() => conversations.asked, () => symbionts.loaded, waiting.all, waiting.finished],
    notice,
    {
      immediate: true,
    },
  )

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
    stopEdges()
    hearHidden([], () => false)
    for (const stop of stops) stop()
  })
}
