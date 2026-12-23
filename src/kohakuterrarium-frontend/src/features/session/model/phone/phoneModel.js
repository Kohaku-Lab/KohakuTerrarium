/** Rows of a phone session: its conversations and what each creature runs on, from the instance and the chat store. */

import { creatureNameFor } from "@/features/session/model/creatureKeys"
import { conversationOptions, isCreatureBusy } from "@/features/session/model/sessionModel"

/** The model a creature runs, live from the chat store first. */
export function modelOfCreature(instance, chat, name) {
  if (!name) return ""
  const live = liveInfoOf(instance, chat, name)
  const c = (instance?.creatures || []).find((x) => x.name === name)
  return live?.llmName || live?.model || c?.llm_name || c?.model || ""
}

/** {maxContext, contextWindow} of a creature's model, live from the chat store first; 0 / null when unknown. */
export function contextOfCreature(instance, chat, name) {
  if (!name) return { maxContext: 0, contextWindow: null }
  const live = liveInfoOf(instance, chat, name)
  const c = (instance?.creatures || []).find((x) => x.name === name)
  return {
    maxContext: live?.maxContext || c?.max_context || 0,
    contextWindow: live?.contextWindow || c?.context_window || null,
  }
}

function liveInfoOf(instance, chat, name) {
  const key = (
    conversationOptions(instance, chat?._rootSourceName).find(
      (o) => o.kind === "creature" && o.name === name,
    ) || {}
  ).key
  return (key && chat?.modelByTab?.[key]) || chat?.modelByTab?.[name]
}

/**
 * Conversation rows: {key, kind, name, status, privileged, busy, unread,
 * active, detail}. `detail` is an agent's model or a channel's description.
 */
export function conversationRows(instance, chat) {
  const rootName = chat?._rootSourceName || null
  const channels = new Map((instance?.channels || []).map((c) => [c.name, c]))
  return conversationOptions(instance, rootName).map((o) => ({
    ...o,
    busy: isCreatureBusy(chat, o.key),
    unread: o.key === chat?.activeTab ? 0 : chat?.unreadCounts?.[o.key] || 0,
    active: o.key === chat?.activeTab,
    detail:
      o.kind === "creature"
        ? modelOfCreature(instance, chat, o.name)
        : channels.get(o.name)?.description || "",
  }))
}

/** The creature whose conversation `tab` is, or "" for a channel or nothing. */
export function creatureOfTab(instance, tab, rootName) {
  if (!tab || tab.startsWith("ch:")) return ""
  const name = creatureNameFor(tab, rootName)
  return (instance?.creatures || []).some((c) => c.name === name) ? name : ""
}
