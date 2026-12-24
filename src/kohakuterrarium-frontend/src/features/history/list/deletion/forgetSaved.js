import { keepText, readTexts } from "@/features/canvas/waiting/waitingTexts"
import { dropDrafts } from "@/features/session/chat/drafts"
import { useSessionDeleteStore } from "@/features/shell/store/sessionDelete"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

/**
 * Drop what this window keeps of sessions that are gone: their texts, drafts, tabs and rows.
 * Returns whether a tab of one was open.
 */
export function forgetSaved(names) {
  if (!names.length) return false
  let wasOpen = false
  for (const name of names) {
    for (const key of Object.keys(readTexts(name))) keepText(name, key, null)
    dropDrafts(name)
    if (useTabsStore().closeDeleted(name)) wasOpen = true
  }
  useSessionDeleteStore().completed = { names }
  return wasOpen
}
