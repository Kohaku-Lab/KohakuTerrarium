/** The user's remarks on places of a question that are not sent yet, kept on this device by version. */

import { reactive } from "vue"

import { keepWork, readKept } from "@/platform/prefs/keptWork"

const KEY = "kt.question.remarks"
const isList = (list) => Array.isArray(list) && list.every((one) => typeof one?.text === "string")
const kept = reactive(new Map(Object.entries(readKept(KEY, isList))))

/** `[{place, text}]` for the version `id`; `at` is what a view needs to mark the place again. */
export const remarksOf = (id) => kept.get(id) || []

export function keepRemarks(id, list) {
  if (list.length) kept.set(id, list)
  else kept.delete(id)
  keepWork(KEY, id, list.length ? list : null)
}
