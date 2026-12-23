/** Open a pearl of any session where it was made: in its session, on the canvas. */

import { useWantedPearl } from "@/features/canvas/store/wantedPearl"
import { resumeNode } from "@/features/history/list/historyRows"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

/**
 * Go to the session of `pearl` (its `session` row from the server), resuming it when
 * it does not run. Returns false when it was not opened, as when the user cancels.
 */
export async function openPearl(pearl, session) {
  const conversations = useConversationsStore()
  let live = conversations.liveBySavedName.get(session.name)
  if (!live) {
    await conversations.fetchAll()
    live = conversations.liveBySavedName.get(session.name)
  }
  const id = live
    ? await conversations.openSurface(live, "chat")
    : await useTabsStore().createSession({
        kind: "resume",
        sessionName: session.name,
        attachMode: "chat",
        onNode: resumeNode(session),
      })
  if (!id) return false
  useWantedPearl().want(id, { pearlId: pearl.pearl_id, creature: pearl.creature })
  return true
}
