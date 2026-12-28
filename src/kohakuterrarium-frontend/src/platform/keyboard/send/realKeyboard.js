/**
 * Whether a key comes from a real keyboard or from one on the screen.
 *
 * What tells is a letter or a digit that had a `code` and was held as a finger holds a real key.
 * On Android letters of the screen have no `code`, but its Enter may have one, so Enter itself
 * says nothing. Safari and Windows give letters of the screen a code too: there a keyboard is seen
 * by the room it takes, and one that floats by its keys, which are down and up in one moment.
 * In doubt, on a device for fingers, it is one on the screen.
 */

import { useSoftKeyboard } from "../../device/useSoftKeyboard.js"

const HELD_MS = 20
const AT_ONCE_MS = 4

const WRITES = /^(Key|Digit|Numpad\d)/

const downs = new Map()
let held = false
let watching = false

function onDown(event) {
  if (!event.code) held = false
  else if (!event.repeat && WRITES.test(event.code)) downs.set(event.code, event.timeStamp)
}

function onUp(event) {
  if (!downs.has(event.code)) return
  const since = event.timeStamp - downs.get(event.code)
  downs.delete(event.code)
  if (since <= AT_ONCE_MS) held = false
  else if (since >= HELD_MS) held = true
}

/** Listen to the keys. Called before anything of the page keeps keys to itself. */
export function watchKeys() {
  if (watching || typeof window === "undefined") return
  watching = true
  window.addEventListener("keydown", onDown, true)
  window.addEventListener("keyup", onUp, true)
}

/** Whether this device is for fingers first, so that its keyboard may be one on the screen. */
export const isForFingers = () => Boolean(window.matchMedia?.("(pointer: coarse)").matches)

export function isRealKey(event) {
  watchKeys()
  if (/Android/.test(navigator.userAgent)) return held && Boolean(event.code)
  if (useSoftKeyboard().isOpen.value) return false
  if (!event.code && navigator.maxTouchPoints > 0) return false
  return held || !isForFingers()
}
