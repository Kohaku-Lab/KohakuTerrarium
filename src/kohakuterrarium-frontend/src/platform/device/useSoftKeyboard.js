/**
 * useSoftKeyboard: whether an on-screen keyboard is up, and how much of the
 * page it covers.
 *
 * Chrome on Android makes the page itself lower (`interactive-widget` in
 * index.html), so there it covers nothing. Safari and older web views lay it
 * over the page: `covered` is then its height in pixels of the screen, and `--kt-keyboard`
 * the same in pixels of the page, for the shell and the sheets to stay above it. `visible`
 * is the height that is left, in pixels of the screen.
 * The Android app reports open and closed through `window.KohakuBridge`.
 *
 * A keyboard put away leaves its field focused, and Android shows it again at
 * a tap on anything that keeps that focus: such a tap ends the focus first.
 */

import { ref } from "vue"

// Smaller changes are browser bars coming and going.
const KEYBOARD_MIN = 120
const TYPED = "input, textarea, select, [contenteditable='true'], [contenteditable='']"
const UNTYPED = ["button", "checkbox", "radio", "range", "color", "file", "submit", "reset"]

const isOpen = ref(false)
const covered = ref(0)
const visible = ref(typeof window === "undefined" ? 0 : window.innerHeight)

let initialized = false
let tallest = { width: 0, height: 0, outer: 0 }
let bridged = false
// The field that kept the focus when its keyboard was put away.
let putAway = null
let undo = []

const isTouch = () => Boolean(window.matchMedia?.("(pointer: coarse)").matches)

function isTyping() {
  const el = document.activeElement
  return Boolean(el?.matches?.(TYPED)) && !UNTYPED.includes(el.type)
}

function setOpen(open) {
  if (open || !isTyping()) putAway = null
  else if (isOpen.value) putAway = document.activeElement
  isOpen.value = open
}

function onPress(event) {
  if (!putAway || putAway !== document.activeElement || putAway.contains(event.target)) return
  putAway.blur()
}

function measure(event) {
  const view = window.visualViewport
  const height = view ? view.height * view.scale : window.innerHeight
  visible.value = height
  // On Windows it is the user who makes a window lower, on Android its keyboard does.
  const outer = /Win/.test(navigator.platform) ? window.outerHeight : 0
  if (window.innerWidth !== tallest.width || outer !== tallest.outer)
    tallest = { width: window.innerWidth, height: 0, outer }
  tallest.height = Math.max(tallest.height, height, window.innerHeight)

  const hidden = window.innerHeight - height
  // A tap elsewhere ends the typing before the keyboard goes: the page keeps its room until
  // the view changes, so that what is tapped does not move away under the finger.
  const typed = isTouch() && (isTyping() || (isOpen.value && event?.type !== "resize"))
  covered.value = typed && hidden > KEYBOARD_MIN ? Math.round(hidden) : 0
  document.documentElement.style.setProperty(
    "--kt-keyboard",
    `calc(${covered.value}px / var(--kt-zoom, 1))`,
  )
  // Safari scrolls the page to the field; the shell has already made room for it.
  // Chrome in desktop mode moves only its view of the page, which `scrollTo` leaves there.
  if (covered.value && (view.offsetTop || window.scrollY)) {
    window.scrollTo(0, 0)
    if (view.offsetTop) document.documentElement.scrollIntoView()
  }
  if (!bridged) setOpen(typed && tallest.height - height > KEYBOARD_MIN)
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
      const stop = bridge.addKeyboardListener((open) => setOpen(Boolean(open)))
      if (typeof stop === "function") undo.push(stop)
      bridged = true
    } catch {
      bridged = false
    }
  }
  on(window, "resize")
  on(document, "focusin")
  on(document, "focusout")
  document.addEventListener("pointerdown", onPress, true)
  undo.push(() => document.removeEventListener("pointerdown", onPress, true))
  if (window.visualViewport) {
    on(window.visualViewport, "resize")
    on(window.visualViewport, "scroll")
  }
  measure()
}

export function useSoftKeyboard() {
  initialize()
  return { isOpen, covered, visible }
}

export function _resetSoftKeyboardForTests() {
  for (const stop of undo) stop()
  undo = []
  initialized = bridged = isOpen.value = false
  covered.value = 0
  putAway = null
  tallest = { width: 0, height: 0, outer: 0 }
}
