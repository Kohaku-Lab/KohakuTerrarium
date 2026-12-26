/**
 * Whether a key comes from a real keyboard or from one on the screen.
 *
 * Android gives a key of the screen no `code`. Safari and Windows give it the code of a real
 * one: there a keyboard is seen by the room it takes, and one that floats by its keys, which are
 * down and up in one moment, while a finger on a real key takes longer. In doubt, on a device
 * for fingers, it is one on the screen.
 */

import { useSoftKeyboard } from "../../device/useSoftKeyboard.js"

const HELD_MS = 20
const AT_ONCE_MS = 4

const downs = new Map()
let held = false
let watching = false

function onDown(event) {
  if (!event.repeat && event.code) downs.set(event.code, event.timeStamp)
}

function onUp(event) {
  const since = event.timeStamp - downs.get(event.code)
  downs.delete(event.code)
  if (!event.code || since <= AT_ONCE_MS) held = false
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
  if (/Android/.test(navigator.userAgent)) return Boolean(event.code)
  if (useSoftKeyboard().isOpen.value) return false
  if (!event.code && navigator.maxTouchPoints > 0) return false
  return held || !isForFingers()
}
