/** Ownership of live chat tabs across changes to the session roster. */

import { usePearlStore } from "@/features/canvas/store/pearls"
import { useMemoryStore } from "@/features/memory/store/memory"
import { draftKeyFor } from "@/features/chat/composer/drafts"
import { writeLocalPref } from "@/platform/prefs/uiPrefs"
import { scopeOfStoreId } from "@/platform/scope/useScope"

const TAB_BUCKETS = [
  "eventsByTab",
  "historyPageByTab",
  "_historyPositionByTab",
  "_shownPositionByTab",
  "branchViewByTab",
  "_browsedBranchByTab",
  "_servedBranchByTab",
  "branchOperationByTab",
  "pearlRevisionByTab",
  "inlineUiStateByTab",
  "tokenUsage",
  "unreadCounts",
  "firstUnreadByTab",
  "attentionByTab",
  "_attentionStreamTextByTab",
  "queuedMessagesByTab",
  "_queuedFollowUpByTab",
  "waitingByTab",
  "unsavedByTab",
  "processingByTab",
  "_workByTab",
  "modelRecoveryByTab",
  "silenceByTab",
  "outputsWaitingByTab",
  "toolArgsProgressByTab",
  "toolDraftByTab",
  "modelByTab",
  "capabilitiesByTab",
]

/** Release cached memory entries when this chat unbinds from its session. */
export function releaseRoster(chat, pinia) {
  const memory = useMemoryStore(pinia)
  for (const tab of Object.keys(chat.creatureIdsByTab)) memory.forget(chat._instanceId, tab)
  chat.creatureIdsByTab = {}
  chat.creatureNames = {}
}

function forgetTab(chat, tab) {
  const baseDraft = draftKeyFor(chat._instanceId, tab)
  if (baseDraft) writeLocalPref(baseDraft, null)
  useMemoryStore().forget(chat._instanceId, tab)
  usePearlStore(scopeOfStoreId(chat.$id)).forget(tab)
  chat.memoryRevision++
  chat._endTabLifetime(tab)
  chat._dropHistoryController(tab)
  chat.invalidateCommandInventory(tab)
  chat._historyRequestSeqByTab[tab] = (chat._historyRequestSeqByTab[tab] || 0) + 1
  chat._historyMutationSeqByTab[tab] = (chat._historyMutationSeqByTab[tab] || 0) + 1
  for (const field of TAB_BUCKETS) delete chat[field][tab]
  delete chat.composerFilesByTab?.[tab]
  if (chat.tabs.includes(tab)) chat.messagesByTab[tab] = []
  else delete chat.messagesByTab[tab]
  chat._rebuildMessageIndexes(tab)
  for (const [key, job] of Object.entries(chat.runningJobs))
    if (job.tab === tab) delete chat.runningJobs[key]
  chat._checkJobTimer()
}

function modelInfo(c) {
  return {
    model: c.model || "",
    llmName: c.llm_name || c.model || "",
    configName: c.config_name || "",
    configRef: c.config_ref || "",
    maxContext: c.max_context || 0,
    contextWindow: c.context_window || null,
    compactThreshold: c.compact_threshold || 0,
    contextLimit: c.context_limit || 0,
    contextLength: c.context_length ?? null,
    given: c.given || null,
  }
}

/** Go on with a conversation whose creature or channel got another name, here or anywhere else. */
function followNames(chat, members, channels) {
  for (const { creature_id: id, name } of members) {
    const known = chat.creatureIdsByTab
    if (!id || Object.hasOwn(known, name)) continue
    const before = Object.keys(known).find((tab) => tab !== "root" && known[tab] === id)
    if (before && !members.some((one) => one.name === before)) chat.retarget(before, name)
  }
  for (const { name, former_names: former = [] } of channels) {
    const before = former.findLast((one) => chat.tabs.includes(`ch:${one}`))
    if (before && !channels.some((one) => one.name === before))
      chat.retarget(`ch:${before}`, `ch:${name}`)
  }
}

/** Call the creatures that wrote `rows` of a channel, and those they answer, as they are called now. */
export function nameSenders(chat, rows) {
  for (const row of rows) {
    const now = chat.creatureNames[row.senderId]
    if (now && row.sender !== now) row.sender = now
    const quoted = chat.creatureNames[row.quote?.sender_id]
    if (quoted && row.quote.sender !== quoted) row.quote = { ...row.quote, sender: quoted }
  }
}

function adoptNames(chat, members) {
  const names = {}
  for (const { name, former_ids: former = [] } of members) for (const id of former) names[id] = name
  for (const { name, creature_id: id } of members) if (id) names[id] = name
  const known = chat.creatureNames
  if (Object.keys(names).every((id) => names[id] === known[id])) return
  const now = new Map(Object.keys(names).map((id) => [known[id], names[id]]))
  // One that left keeps the name it had last.
  chat.creatureNames = { ...known, ...names }
  for (const [tab, rows] of Object.entries(chat.messagesByTab)) {
    if (!tab.startsWith("ch:")) continue
    nameSenders(chat, rows)
    for (const row of rows)
      if (row.answeredBy?.some((name) => now.has(name)))
        row.answeredBy = row.answeredBy.map((name) => now.get(name) ?? name)
  }
}

/** Whether a session still has the creature or channel of a tab, as far as it says who it has. */
export function isStillThere(instance, tab) {
  const isChannel = tab.startsWith("ch:")
  const there = (isChannel ? instance.channels : instance.creatures) || []
  if (!there.length || tab === "root") return true
  return there.some(({ name }) => name === (isChannel ? tab.slice(3) : tab))
}

/** Adopt the roster and clear state of tabs replaced by a new creature id. */
export function syncRoster(chat, instance, initial = false) {
  const members = (instance.creatures || []).filter((c) => c?.name)
  if (!initial && !members.length) return
  if (!initial) followNames(chat, members, instance.channels || [])
  adoptNames(chat, members)
  const root = (instance.has_root && members.find((c) => c.is_root)?.name) || null
  const current = new Map(members.map((c) => [c.name, c]))
  if (root) current.set("root", current.get(root))
  const previous = chat.creatureIdsByTab
  const changed = []
  const ids = { ...previous }
  for (const [tab, c] of current) {
    const id = c.creature_id || ""
    if (previous[tab] && id && previous[tab] !== id) forgetTab(chat, tab)
    if (initial || !Object.hasOwn(previous, tab) || previous[tab] !== id) changed.push(tab)
    ids[tab] = id
  }
  if (changed.length) chat.creatureIdsByTab = ids
  chat._rootSourceName = root
  for (const tab of changed) {
    const c = current.get(tab)
    chat.modelByTab[tab] = modelInfo(c)
    chat.capabilitiesByTab[tab] = c.capabilities || null
  }
  chat._adoptCreatureUsage(instance)
  if (initial) return
  chat._noteAway(instance)
  if (current.has(chat._awaitedTab)) chat.openTab(chat._awaitedTab)
  if (chat._socketTab && !current.has(chat._socketTab)) {
    chat._connectTerrarium(chat._instanceGraphId, chat._instanceGeneration)
  } else {
    for (const tab of changed)
      if (chat.visibleTabs.includes(tab)) void chat.ensureVisibleHistory(tab)
  }
}
