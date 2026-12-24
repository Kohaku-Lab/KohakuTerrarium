/** What the user wrote in pearls and this device still holds, by the session it belongs to. */

import { ref } from "vue"

import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { keepWork, readKept } from "@/platform/prefs/keptWork"

const PREFIX = "kt.v2.canvas.drafts."

/** Changes whenever a text of this window or another one did. */
export const textsChanged = ref(0)

const isDraft = (draft) =>
  [draft?.basedOn, draft?.title, draft?.content].every((part) => typeof part === "string")

export const textsKey = (session) => `${PREFIX}${session}`
export const readTexts = (session) => readKept(textsKey(session), isDraft)

/** Keep `text` as the one of the pearl `key`, `null` drops it. */
export function keepText(session, key, text) {
  keepWork(textsKey(session), key, text)
  textsChanged.value += 1
}

/** Whether a text was written for the host and account in use, or before anyone had logged in. */
function isHere({ place }) {
  const here = getRuntimeScope()
  return !place || place === here || place === here.replace(/:.*$/s, ":__anonymous__")
}

/** The texts to be saved without the user, as `{session: [pearl key]}`. */
export function waitingTexts() {
  const sessions = Object.keys(localStorage)
    .filter((key) => key.startsWith(PREFIX))
    .map((key) => key.slice(PREFIX.length))
  const waiting = sessions.map((session) => [session, waitingIn(session)])
  return Object.fromEntries(waiting.filter(([, keys]) => keys.length))
}

/** The keys of the pearls of `session` whose text waits. */
export function waitingIn(session) {
  const texts = Object.entries(readTexts(session))
  return texts.filter(([, text]) => text.waits && isHere(text)).map(([key]) => key)
}

const titles = (texts) => [...new Set(texts.map((text) => text.title.trim() || "…"))].join(", ")

/** The titles of the texts of `session` that wait, or of `all` that are not saved, for a sentence. */
export function textTitles(session, { all = false } = {}) {
  const texts = readTexts(session)
  return titles(all ? Object.values(texts) : waitingIn(session).map((key) => texts[key]))
}
