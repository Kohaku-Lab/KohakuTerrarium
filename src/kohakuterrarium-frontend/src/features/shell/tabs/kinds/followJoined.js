/**
 * The way of an open tab to the id its session goes on under: a merge ended it, or the
 * machine of its first part is away.
 */

import { useWantedPearl } from "@/features/canvas/store/wantedPearl"
import { useChatStore } from "@/features/chat/store/chat"
import { keptTabs } from "@/features/chat/store/keptTabs"
import { moveDrafts } from "@/features/session/chat/drafts"
import { creatureNameFor } from "@/features/session/model/creatureKeys"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

/** The key of the conversation read in `tab`, also while its creature is not back yet or the page has not shown it. */
function readIn(tab) {
  const chat = useChatStore(tab.target)
  return chat._awaitedTab || chat.activeTab || keptTabs(tab.target)?.activeTab
}

/**
 * The conversation of `loaded` that goes on with the one read in `tab`, or null.
 * `before` is the ended session when it is still known: names may have changed.
 */
function placeIn(loaded, tab, before) {
  const chat = useChatStore(tab.target)
  const there = before?.creatures || []
  const lead = (there.find((one) => one.is_lead) || there[0])?.name
  const shown = readIn(tab)
  if (shown === "root" && !chat._rootSourceName && loaded.has_root) return shown
  const read = creatureNameFor(shown, chat._rootSourceName)
  const was = read || lead || tab.config_name || ""
  if (was.startsWith("ch:")) {
    return loaded.channels?.some(({ name }) => `ch:${name}` === was) ? was : null
  }
  const { creature_id: id } = there.find(({ name }) => name === was) || {}
  const members = loaded.creatures || []
  const member =
    members.find((one) => id && one.creature_id === id) || members.find((one) => one.name === was)
  if (!member) return null
  return member.is_root && loaded.has_root ? "root" : member.name
}

/**
 * Let `tab` show `loaded` where its reader was, with what is typed there, what was read of
 * an answer and the pearl it was opened for; a tab nobody looks at moves no other one.
 */
export function followJoined(tab, before, loaded) {
  const tabs = useTabsStore()
  const place = placeIn(loaded, tab, before)
  const moves = tabs.activeId === tab.id || !tabs.isOpen(`attach:${loaded.id}`)
  const { config_name, type } = loaded
  const read = readIn(tab)
  moveDrafts(tab.target, loaded.id, place && read ? { [read]: place } : {})
  useWantedPearl().move(tab.target, loaded.id)
  const chat = useChatStore(loaded.id)
  chat.takeSeen(useChatStore(tab.target))
  tabs.followSession(tab.target, loaded.id, { config_name, type, initialTab: place })
  if (place && moves) chat.openTab(place)
  chat.takeKeptMessages()
  chat.takeKeptAnswers()
}
