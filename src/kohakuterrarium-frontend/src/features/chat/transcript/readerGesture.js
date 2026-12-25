/**
 * Whether the reader moves a scroll view themselves: a wheel or a key upwards, a
 * finger, the scroll bar, or a selection drawn past the edge. A scroll the reader
 * set going (a flick, a smooth key step) belongs to the gesture until it rests, or
 * until a wheel or a key turns it towards the end.
 * `toEnd` is called for a key that asks for the end of the view, `down` for one that
 * goes on towards it.
 */

// How long after its last sign a gesture may still move the view.
const GESTURE_MS = 200
const UP_KEYS = ["ArrowUp", "PageUp", "Home"]
const DOWN_KEYS = ["ArrowDown", "PageDown", " "]

export const isUpKey = (event) =>
  UP_KEYS.includes(event.key) || (event.key === " " && !!event.shiftKey)

const isEndKey = (event) => event.key === "End" || (event.metaKey && event.key === "ArrowDown")
/** A field that takes text has the keys, in which they move the caret. */
export const isWriting = (target) => !!target.closest?.("input, textarea, [contenteditable=true]")

export function createReaderGesture({ toEnd, down } = {}) {
  let view = null
  let held = false
  let onBar = false
  let lastAt = -Infinity

  const sign = () => (lastAt = performance.now())
  /** The reader turns towards the end: what moves the view up from now on is not theirs. */
  const turnDown = () => (lastAt = -Infinity)
  const acting = () => held || performance.now() - lastAt < GESTURE_MS

  function onDown(event) {
    held = !!view?.contains(event.target)
    if (event.type === "pointerdown") onBar = event.pointerType === "mouse" && event.target === view
    if (held) sign()
  }
  function onRelease() {
    if (held) sign()
    held = onBar = false
  }
  // A finger that scrolls ends its pointer at once and is held until it leaves the screen.
  function onCancel(event) {
    if (event.pointerType !== "touch") onRelease()
  }
  // After a click on its text a view scrolls by keys that arrive at the page's body.
  function onKey(event) {
    if (event.target !== document.body && !view?.contains(event.target)) return
    if (isUpKey(event)) sign()
    else if (isWriting(event.target)) return
    else if (isEndKey(event)) {
      turnDown()
      toEnd?.()
    } else if (DOWN_KEYS.includes(event.key)) {
      turnDown()
      down?.()
    }
  }
  const LISTENERS = [
    ["pointerdown", onDown],
    ["touchstart", onDown],
    ["pointerup", onRelease],
    ["pointercancel", onCancel],
    ["touchend", onRelease],
    ["touchcancel", onRelease],
    ["keydown", onKey],
  ]

  function detach() {
    for (const [name, listener] of LISTENERS) document.removeEventListener(name, listener, true)
    view = null
    held = onBar = false
  }

  function attach(viewport) {
    detach()
    view = viewport
    for (const [name, listener] of LISTENERS)
      document.addEventListener(name, listener, { capture: true, passive: true })
  }

  /** The view moved up; while a gesture lasts the movement carries it on. */
  function movedUp() {
    if (acting()) sign()
  }

  return { acting, attach, detach, movedUp, pullsBar: () => onBar, sign, turnDown }
}
