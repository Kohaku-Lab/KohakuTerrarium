const DOUBLE_TAP_MS = 500
// How far from the first the second tap of a double tap may land, in pixels.
const DOUBLE_TAP_PX = 48

let lastTap = -Infinity
let place = { x: 0, y: 0 }
let presses = 0
let held = false
if (typeof window !== "undefined") {
  const how = { capture: true, passive: true }
  window.addEventListener("pointerdown", () => ((held = true), (presses += 1)), how)
  window.addEventListener(
    "pointerup",
    ({ clientX: x = 0, clientY: y = 0 }) => {
      held = false
      lastTap = Date.now()
      place = { x, y }
    },
    how,
  )
  window.addEventListener("pointercancel", () => (held = false), how)
}

/**
 * For a view that opens over the screen: a handler for its captured clicks
 * that drops those which still belong to the tap that opened it, so that the
 * second half of a double tap, or lifting the finger after a long press, never
 * presses what appeared under it. A tap at another place is one of its own.
 */
export function useOpeningTap() {
  const openedBy = lastTap
  const { x, y } = place
  const openedIn = held ? presses : -1
  return (event) => {
    const now = Date.now()
    const lifted = presses === openedIn && now - lastTap < DOUBLE_TAP_MS
    const again =
      now - openedBy < DOUBLE_TAP_MS &&
      Math.hypot(event.clientX - x, event.clientY - y) <= DOUBLE_TAP_PX
    if (!lifted && !again) return
    event.stopPropagation()
    event.preventDefault()
  }
}
