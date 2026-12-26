/** What somebody typed or edited in this browser and has not sent or saved. */

import { dropRecordings } from "@/platform/prefs/keptRecordings"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const DRAFTS = [
  "kt.chat.draft.",
  "kt.chat.drafts.",
  "kt.newSession.draft",
  "kt.v2.canvas.drafts.",
  "kt.v2.files.drafts.",
  "studio:draft:creature:",
  "studio:draft:module:",
]

// Says which server a page has just forgotten it of, to the other pages of this browser.
const FORGOTTEN = "kt.unsent.forgotten"
// A page that slept finds what somebody else has typed meanwhile.
const LATE_MS = 10000

const kept = () =>
  Object.keys(localStorage).filter((key) => DRAFTS.some((prefix) => key.startsWith(prefix)))

/** Whether this browser keeps any of it. */
export const hasUnsentWork = () => kept().length > 0

/** Keep only `left` of it; views write what they hold once more when the page goes. */
function keepOnly(left) {
  const restore = () => {
    kept().forEach((key) => writeLocalPref(key, null))
    Object.entries(left).forEach(([key, value]) => writeLocalPref(key, value))
  }
  restore()
  window.addEventListener("pagehide", restore)
}

/**
 * Remove all of it, here and in the other pages of this browser that use the server `hostId`.
 * The page has to be loaded again next, since its views still hold it; resolves when it may.
 */
export async function forgetUnsentWork(hostId) {
  keepOnly({})
  writeLocalPref(FORGOTTEN, JSON.stringify({ host: hostId || "", at: Date.now() }))
  await dropRecordings()
}

/**
 * Whether the storage `event` says that another page forgot it of the server `hostId`. What
 * this page still writes is not kept then, and it has to be loaded again.
 */
export function forgottenElsewhere(event, hostId) {
  if (event.key !== FORGOTTEN || !event.newValue) return false
  const { host, at } = JSON.parse(event.newValue)
  if (host !== (hostId || "")) return false
  const late = Date.now() - at > LATE_MS
  keepOnly(late ? Object.fromEntries(kept().map((key) => [key, readLocalPref(key)])) : {})
  return true
}
