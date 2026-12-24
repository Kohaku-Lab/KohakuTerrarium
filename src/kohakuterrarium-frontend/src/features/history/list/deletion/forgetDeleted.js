import { keepText, readTexts } from "@/features/canvas/waiting/waitingTexts"
import { dropDrafts } from "@/features/session/chat/drafts"
import { useSessionDeleteStore } from "@/features/shell/store/sessionDelete"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

/**
 * The session kept as `name` was deleted: its tabs close, what was written for it goes and
 * the lists drop it. Returns whether a tab of it was open.
 */
export function forgetDeleted(name) {
  for (const key of Object.keys(readTexts(name))) keepText(name, key, null)
  dropDrafts(name)
  const wasOpen = useTabsStore().closeDeleted(name)
  useSessionDeleteStore().completed = { name }
  return wasOpen
}
