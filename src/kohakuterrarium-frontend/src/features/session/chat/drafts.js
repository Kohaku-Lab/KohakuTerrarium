/** What was typed and not sent, kept for each conversation of a session. */

import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const PREFIX = "kt.chat.draft."

/** The draft key shared with `ChatPanel`, or "" without a session or conversation. */
export function draftKeyFor(instanceId, tab) {
  return instanceId && tab ? `${PREFIX}${instanceId}.${tab}` : ""
}

/**
 * Take the drafts of a session along to the one it goes on as, which keeps its own.
 * `renamed` has the new keys of conversations that changed theirs.
 */
export function moveDrafts(from, to, renamed = {}) {
  const old = `${PREFIX}${from}.`
  for (const key of Object.keys(localStorage).filter((one) => one.startsWith(old))) {
    const tab = key.slice(old.length)
    const next = draftKeyFor(to, renamed[tab] || tab)
    if (readLocalPref(next)) continue
    writeLocalPref(next, readLocalPref(key))
    writeLocalPref(key, null)
  }
}
