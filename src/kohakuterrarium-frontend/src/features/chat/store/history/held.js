/**
 * How much of a conversation the page holds. Of one that goes on for hours only
 * the newest records stay; earlier ones are read again when somebody scrolls up to them.
 */

import { toRaw } from "vue"

import { chatViewState } from "@/features/chat/transcript/chatRenderWindow"

// More than `most` records are cut down to the newest `keep` or somewhat more.
const FEW = { most: 1200, keep: 600 }
// For a view that keeps many rows ready above its end.
const MANY = { most: 4000, keep: 2400 }

const viewsOf = new WeakMap()

/**
 * Tell of a view of the conversations of `chat`: `tab()` is the one it shows, `above()` whether
 * its reader is above the end, `few()` whether it keeps few rows ready. Returns what ends it.
 */
export function noteView(chat, view) {
  const key = toRaw(chat)
  const views = viewsOf.get(key) || new Set()
  viewsOf.set(key, views.add(view))
  return () => views.delete(view)
}

/** Whether somebody left `tab` above its end and comes back to that place. */
const isLeftAbove = (chat, tab) =>
  [...chatViewState(chat).places.keys()].some((key) => key.endsWith(`:${tab}`))

/** What may be held of `tab` as `{ most, keep }`; null while its earlier messages are read. */
export function roomFor(chat, tab) {
  const views = [...(viewsOf.get(toRaw(chat)) || [])].filter((view) => view.tab() === tab)
  if (views.length ? views.some((view) => view.above()) : isLeftAbove(chat, tab)) return null
  return views.some((view) => !view.few()) ? MANY : FEW
}
