import { nextTick } from "vue"

import { keepText, readTexts } from "@/features/canvas/waiting/waitingTexts"
import { dropDrafts } from "@/features/chat/composer/drafts"
import { useSessionDeleteStore } from "@/state/sessions/saved/sessionDelete"
import { useTabsStore } from "@/state/tabs/tabs"

/**
 * Drop what this window keeps of sessions that are gone: their texts, drafts, tabs and rows.
 * Those that can still `comeBack` keep their drafts. Returns whether a tab of one was open.
 */
export async function forgetSaved(names, { comeBack = false } = {}) {
  if (!names.length) return false
  let wasOpen = false
  for (const name of names) {
    for (const key of Object.keys(readTexts(name))) keepText(name, key, null)
    if (!comeBack) dropDrafts(name)
    if (useTabsStore().closeDeleted(name)) wasOpen = true
  }
  useSessionDeleteStore().completed = { names }
  // What is said next is drawn at once, and must not find a tab that is half closed.
  await nextTick()
  return wasOpen
}
