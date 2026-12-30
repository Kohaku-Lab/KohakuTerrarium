/** Rows of a phone session: its conversations and what each creature runs on, from the instance and the chat store. */

import { bareModelName } from "@/features/models/inventory/modelName"
import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import { conversationOptions, creatureWork } from "@/state/sessions/members/creatures"

/**
 * The model a creature runs, of what its chat was told (`live`) and its record `c`. A chat told
 * without a name for it only knows the bare model: the record names it, with its options, as long
 * as it is still that model.
 */
export function modelRun(live, c) {
  if (live?.llmName) return live.llmName
  const bare = live?.model
  const isSame = !bare || bare === c?.model || bare === bareModelName(c?.llm_name)
  return (isSame && c?.llm_name) || bare || c?.model || ""
}

/** The model of the creature `name`, live from the chat store first. */
export function modelOfCreature(instance, chat, name) {
  if (!name) return ""
  const live = liveInfoOf(instance, chat, name)
  const c = (instance?.creatures || []).find((x) => x.name === name)
  return modelRun(live, c)
}

/**
 * {maxContext, contextWindow, limit, length} of a creature, live from the chat store first; 0 / null
 * when unknown. `limit` is how long its conversation gets now, `length` what it is kept to with
 * every model: 0 is all that one holds, null leaves it to the model.
 */
export function contextOfCreature(instance, chat, name) {
  if (!name) return { maxContext: 0, contextWindow: null, limit: 0, length: null }
  const live = liveInfoOf(instance, chat, name)
  const c = (instance?.creatures || []).find((x) => x.name === name)
  const maxContext = live?.maxContext || c?.max_context || 0
  return {
    maxContext,
    contextWindow: live?.contextWindow || c?.context_window || null,
    limit: live?.contextLimit || c?.context_limit || maxContext,
    length: live?.contextLength ?? c?.context_length ?? null,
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
    busy: creatureWork(chat, o.key),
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
