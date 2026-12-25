import { useChatStore } from "@/features/chat/store/chat"
import { openSaved } from "@/state/sessions/saved/openSaved"
import { useSessionDetailStore } from "@/state/sessions/saved/sessionDetail"

/** Open the saved session `name` at the conversation of `creature`, also of one that left it. */
export function openSavedCreature(name, title, creature) {
  useChatStore(`session:${name}`).landing = { tab: creature }
  useSessionDetailStore(name).setTab("conv")
  openSaved({ key: name, label: title })
}
