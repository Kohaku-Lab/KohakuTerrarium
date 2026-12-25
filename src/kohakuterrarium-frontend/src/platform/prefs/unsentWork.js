/** What somebody typed or edited in this browser and has not sent or saved. */

import { writeLocalPref } from "@/platform/prefs/uiPrefs"

const DRAFTS = [
  "kt.chat.draft.",
  "kt.chat.drafts.",
  "kt.newSession.draft",
  "kt.v2.canvas.drafts.",
  "kt.v2.files.drafts.",
  "studio:draft:creature:",
  "studio:draft:module:",
]

const kept = () =>
  Object.keys(localStorage).filter((key) => DRAFTS.some((prefix) => key.startsWith(prefix)))

/** Whether this browser keeps any of it. */
export const hasUnsentWork = () => kept().length > 0

const remove = () => kept().forEach((key) => writeLocalPref(key, null))

/** Remove all of it; the page has to be loaded again next, since its views still hold it. */
export function forgetUnsentWork() {
  remove()
  // Views write what they hold once more when the page goes.
  window.addEventListener("pagehide", remove)
}
