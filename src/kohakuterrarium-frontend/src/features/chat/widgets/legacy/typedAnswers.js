/** What the user typed into questions and has not given as the answer, kept on this device by question. */

import { reactive } from "vue"

import { keepWork, readKept } from "@/platform/prefs/keptWork"

const KEY = "kt.chat.answers"
const KEPT = 50

const isText = (text) => typeof text === "string"
// Also holds a text this device has no room for.
const typed = reactive(new Map(Object.entries(readKept(KEY, isText))))

/** What was typed into the question `id`, also when its card or the page was loaded anew; "" for nothing. */
export const typedAnswer = (id) => typed.get(id) ?? ""

/** Keep `text` for the question `id`, for the newest questions only; a blank one drops it. */
export function keepTypedAnswer(id, text) {
  if (!id) return
  const kept = text.trim() ? text : null
  typed.delete(id)
  if (kept) typed.set(id, kept)
  if (typed.size > KEPT) typed.delete(typed.keys().next().value)
  keepWork(KEY, id, kept)
  for (const old of Object.keys(readKept(KEY, isText)).slice(0, -KEPT)) keepWork(KEY, old, null)
}

/** The question `id` was answered by the user, or given up. */
export const dropTypedAnswer = (id) => keepTypedAnswer(id, "")
