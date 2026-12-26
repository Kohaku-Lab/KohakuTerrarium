/**
 * Whether the reader moves a scroll view themselves: a wheel or a key upwards, a
 * finger, the scroll bar, the middle button, Tab to something that is out of view, or
 * a selection drawn past the edge. A scroll the reader
 * set going (a flick, a smooth key step) belongs to the gesture until it rests, or
 * until a wheel or a key turns it towards the end.
 * `toEnd` is called for a key that asks for the end of the view, `down` for one that
 * goes on towards it.
 */

// How long after its last sign a gesture may still move the view, and how many pictures: a page
// that was busy draws the movement late. A hidden page draws none, so that has an end too.
const GESTURE_MS = 200
const GESTURE_FRAMES = 3
const GESTURE_MOST_MS = 3000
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
  // The view may follow the mouse after a click with the middle button, until the next click or key.
  let drifts = false
  let tabbedAt = -Infinity
  let lastAt = -Infinity
  let framesLeft = 0
  let frame = null

  function sign() {
    lastAt = performance.now()
    framesLeft = GESTURE_FRAMES
    frame ??= requestAnimationFrame(drawn)
  }
  function drawn() {
    framesLeft -= 1
    frame = framesLeft > 0 ? requestAnimationFrame(drawn) : null
  }
  /** The reader turns towards the end: what moves the view up from now on is not theirs. */
  function turnDown() {
    drifts = false
    lastAt = -Infinity
  }
  const isRecent = (at, ms = GESTURE_MS) => performance.now() - at < ms
  const acting = () =>
    held || drifts || isRecent(lastAt) || (framesLeft > 0 && isRecent(lastAt, GESTURE_MOST_MS))

  function onDown(event) {
    held = !!view?.contains(event.target)
    drifts = held && event.button === 1 && !event.target.closest?.("a")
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
    drifts = false
    if (event.key === "Tab") tabbedAt = performance.now()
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
  // The browser brings what gets the focus into view before it says so.
  function onFocus(event) {
    if (isRecent(tabbedAt) && view?.contains(event.target)) sign()
  }
  const LISTENERS = [
    ["pointerdown", onDown],
    ["touchstart", onDown],
    ["pointerup", onRelease],
    ["pointercancel", onCancel],
    ["touchend", onRelease],
    ["touchcancel", onRelease],
    ["keydown", onKey],
    ["focusin", onFocus],
  ]

  /** What the hand does now is not meant for the view. */
  function drop() {
    held = onBar = false
    turnDown()
  }

  function detach() {
    for (const [name, listener] of LISTENERS) document.removeEventListener(name, listener, true)
    if (frame !== null) cancelAnimationFrame(frame)
    frame = null
    framesLeft = 0
    view = null
    held = onBar = drifts = false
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

  return { acting, attach, detach, drop, movedUp, pullsBar: () => onBar, sign, turnDown }
}
