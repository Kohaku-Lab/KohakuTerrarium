import { useChatStore } from "@/features/chat/store/chat"
import { openSaved } from "@/features/history/list/openSaved"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"

/** Open the saved session `name` at the conversation of `creature`, also of one that left it. */
export function openSavedCreature(name, title, creature) {
  useChatStore(`session:${name}`).landing = { tab: creature }
  useSessionDetailStore(name).setTab("conv")
  openSaved({ key: name, label: title })
}
