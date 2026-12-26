/** The conversations whose next answer is read because the user spoke to them. */

import { shallowReactive } from "vue"

const bySession = new Map()

/** The conversations of the store `chat` that wait, a set of their tabs. */
export function awaitedIn(chat) {
  if (!bySession.has(chat.$id)) bySession.set(chat.$id, shallowReactive(new Set()))
  return bySession.get(chat.$id)
}

/** Conversations whose turn the user has stopped: what stands there then is not read. */
const stopped = new Set()
const nameOf = (chat, tab) => `${chat.$id}\n${tab}`
export const noteStopped = (chat, tab) => stopped.add(nameOf(chat, tab))
export const takeStopped = (chat, tab) => stopped.delete(nameOf(chat, tab))

/** The answer to what is sent to `tab` now is to be read. */
export const awaitAnswer = (chat, tab) => awaitedIn(chat).add(tab)
