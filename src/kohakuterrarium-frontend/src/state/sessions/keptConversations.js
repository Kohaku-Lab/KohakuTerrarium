/** Which conversations of a session are open in this browser, and which one is read. */

import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const keyOf = (session) => `chat-tabs-${session}`

/** `{ tabs, activeTab, secondTab }` of `session`; null when nothing is kept. */
export const keptTabs = (session) => readLocalJsonPref(keyOf(session), null)

export const keepTabs = (session, tabs) => writeLocalJsonPref(keyOf(session), tabs)
