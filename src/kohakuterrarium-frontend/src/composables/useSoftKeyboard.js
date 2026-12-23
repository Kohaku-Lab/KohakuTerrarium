/**
 * useSoftKeyboard: whether an on-screen keyboard is up, and how much of the
 * page it covers.
 *
 * Chrome on Android makes the page itself lower (`interactive-widget` in
 * index.html), so there it covers nothing. Safari and older web views lay it
 * over the page: `covered` is then its height in CSS pixels, also set as the
 * `--kt-keyboard` property for the shell and the sheets to stay above it.
 * The Android app reports open and closed through `window.KohakuBridge`.
 */

import { ref } from "vue"

// Smaller changes are browser bars coming and going.
const KEYBOARD_MIN = 120
const TYPED = "input, textarea, select, [contenteditable='true'], [contenteditable='']"
const UNTYPED = ["button", "checkbox", "radio", "range", "color", "file", "submit", "reset"]

const isOpen = ref(false)
const covered = ref(0)

let initialized = false
let tallest = { width: 0, height: 0 }
let bridged = false
let undo = []

const isTouch = () => Boolean(window.matchMedia?.("(pointer: coarse)").matches)

function isTyping() {
  const el = document.activeElement
  return Boolean(el?.matches?.(TYPED)) && !UNTYPED.includes(el.type)
}

function measure() {
  const view = window.visualViewport
  const visible = view ? view.height * view.scale : window.innerHeight
  if (window.innerWidth !== tallest.width) tallest = { width: window.innerWidth, height: 0 }
  tallest.height = Math.max(tallest.height, visible, window.innerHeight)

  const hidden = window.innerHeight - visible
  covered.value = isTouch() && isTyping() && hidden > KEYBOARD_MIN ? Math.round(hidden) : 0
  document.documentElement.style.setProperty("--kt-keyboard", `${covered.value}px`)
  // Safari scrolls the page to the field; the shell has already made room for it.
  if (covered.value && (view.offsetTop || window.scrollY)) window.scrollTo(0, 0)
  if (!bridged) isOpen.value = isTouch() && isTyping() && tallest.height - visible > KEYBOARD_MIN
}

function on(target, type) {
  target.addEventListener(type, measure)
  undo.push(() => target.removeEventListener(type, measure))
}

function initialize() {
  if (initialized || typeof window === "undefined") return
  initialized = true
  const bridge = window.KohakuBridge
  if (typeof bridge?.addKeyboardListener === "function") {
    try {
      const stop = bridge.addKeyboardListener((open) => (isOpen.value = Boolean(open)))
      if (typeof stop === "function") undo.push(stop)
      bridged = true
    } catch {
      bridged = false
    }
  }
  on(window, "resize")
  on(document, "focusin")
  on(document, "focusout")
  if (window.visualViewport) {
    on(window.visualViewport, "resize")
    on(window.visualViewport, "scroll")
  }
  measure()
}

export function useSoftKeyboard() {
  initialize()
  return { isOpen, covered }
}

export function _resetSoftKeyboardForTests() {
  for (const stop of undo) stop()
  undo = []
  initialized = bridged = isOpen.value = false
  covered.value = 0
  tallest = { width: 0, height: 0 }
}
