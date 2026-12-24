/**
 * Whether the reader moves a scroll view themselves: a wheel or a key upwards, a
 * finger, the scroll bar, or a selection drawn past the edge. A scroll the reader
 * set going (a flick, a smooth key step) belongs to the gesture until it rests.
 */

// How long after its last sign a gesture may still move the view.
const GESTURE_MS = 200
const UP_KEYS = ["ArrowUp", "PageUp", "Home"]

export const isUpKey = (event) =>
  UP_KEYS.includes(event.key) || (event.key === " " && !!event.shiftKey)

export function createReaderGesture() {
  let view = null
  let held = false
  let lastAt = -Infinity

  const sign = () => (lastAt = performance.now())
  const acting = () => held || performance.now() - lastAt < GESTURE_MS

  function onDown(event) {
    held = !!view?.contains(event.target)
    if (held) sign()
  }
  function onRelease() {
    if (held) sign()
    held = false
  }
  // A finger that scrolls ends its pointer at once and is held until it leaves the screen.
  function onCancel(event) {
    if (event.pointerType !== "touch") onRelease()
  }
  // After a click on its text a view scrolls by keys that arrive at the page's body.
  function onKey(event) {
    if (isUpKey(event) && (event.target === document.body || view?.contains(event.target))) sign()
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
    held = false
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

  return { acting, attach, detach, movedUp, sign }
}
