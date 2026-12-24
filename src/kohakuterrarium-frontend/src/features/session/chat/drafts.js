/** What was typed and not sent, kept for each conversation of a session. */

import { unsentKeyFor } from "@/features/chat/store/unanswered"
import { readKept, keepWork } from "@/platform/prefs/keptWork"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const PREFIX = "kt.chat.draft."
// The unsaved edits of files and pages, by name.
const UNSAVED = /^kt\..*\.drafts\./

/** The draft key shared with `ChatPanel`, or "" without a session or conversation. */
export function draftKeyFor(instanceId, tab) {
  return instanceId && tab ? `${PREFIX}${instanceId}.${tab}` : ""
}

/**
 * Take what this device keeps of a session along to the one it goes on as: what was
 * typed and not sent or saved, and what is open. That one keeps all it has of its own.
 * `renamed` has the new keys of conversations that changed theirs.
 */
export function moveDrafts(from, to, renamed = {}) {
  const typed = `${PREFIX}${from}.`
  const isOf = (key) => key.startsWith("kt.") && `${key}.`.includes(`.${from}.`)
  for (const key of Object.keys(localStorage).filter(isOf)) {
    const tab = key.startsWith(typed) && key.slice(typed.length)
    const next = tab
      ? draftKeyFor(to, renamed[tab] || tab)
      : `${key}.`.replace(`.${from}.`, () => `.${to}.`).slice(0, -1)
    if (UNSAVED.test(key)) {
      const there = readKept(next, () => true)
      const named = (entry) =>
        key === unsentKeyFor(from) ? { ...entry, tab: renamed[entry.tab] || entry.tab } : entry
      for (const [name, entry] of Object.entries(readKept(key, () => true)))
        if (!(name in there) && keepWork(next, name, named(entry))) keepWork(key, name, null)
    } else if (!readLocalPref(next)) {
      writeLocalPref(next, readLocalPref(key))
      writeLocalPref(key, null)
    }
  }
}
