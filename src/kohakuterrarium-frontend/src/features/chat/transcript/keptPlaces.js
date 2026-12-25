/**
 * Where a reader is in each conversation, kept for this window over a reload.
 *
 * A message that came while the page was open gets another id once the page is
 * loaded again. So a place names the last message before it that keeps its own
 * (`base`, "" for the start of the conversation) and how many come `after` that;
 * `behind` is how many followed it, `offset` its px below the top of the view.
 */

import { indexOfSemanticKey } from "@/features/chat/transcript/chatRenderWindow"

const KEY = "kt.reading.places"
const MAX_PLACES = 50

const places = new Map()
// Read from before the reload and not brought back yet.
const waiting = new Set()

function read() {
  try {
    for (const [key, place] of JSON.parse(sessionStorage.getItem(KEY)) || []) {
      places.set(key, place)
      waiting.add(key)
    }
  } catch {
    /* nothing that can be read was kept */
  }
}

function write() {
  try {
    sessionStorage.setItem(KEY, JSON.stringify([...places].slice(-MAX_PLACES)))
  } catch {
    /* after a reload the conversation is at its end */
  }
}

read()
addEventListener("pagehide", write)

const keyOf = (message) => message?._historyKeys?.[0]

/** The place of a reader at `messages[index]`; `whole` when the first message is the first of all. */
export function placeAt(messages, index, offset, whole) {
  let at = index
  while (at >= 0 && !keyOf(messages[at])) at -= 1
  if (at < 0 && !whole) return null
  return {
    base: at < 0 ? "" : String(keyOf(messages[at])),
    after: index - at,
    role: messages[index].role,
    behind: messages.length - index,
    offset,
  }
}

/** The message of `place`, null while `messages` do not reach back to it. */
export function messageOf(messages, place, whole) {
  const base = place.base ? indexOfSemanticKey(messages, place.base) : whole ? -1 : null
  if (base === null || (place.base && base < 0)) return null
  const at = Math.min(base + place.after, messages.length - 1)
  const alike = messages.slice(0, at + 1).findLastIndex(({ role }) => role === place.role)
  return messages[Math.max(alike, base, 0)] || null
}

/** Remember `place` for a conversation, or that its reader is at the end (null). */
export function keepPlace(key, place) {
  if (waiting.has(key)) return
  places.delete(key)
  if (place) places.set(key, place)
}

/** The place from before the reload that a conversation has still to go to. */
export const placeBefore = (key) => (waiting.has(key) ? places.get(key) : null)

/** The conversation is where it belongs: from now on its places are kept anew. */
export const placeReached = (key) => waiting.delete(key)
