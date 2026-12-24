const DOUBLE_TAP_MS = 500

let lastTap = -Infinity
let presses = 0
let held = false
if (typeof window !== "undefined") {
  const how = { capture: true, passive: true }
  window.addEventListener("pointerdown", () => ((held = true), (presses += 1)), how)
  window.addEventListener("pointerup", () => ((held = false), (lastTap = Date.now())), how)
  window.addEventListener("pointercancel", () => (held = false), how)
}

/**
 * For a view that opens over the screen: a handler for its captured clicks
 * that drops those which still belong to the tap that opened it, so that the
 * second half of a double tap, or lifting the finger after a long press, never
 * presses what appeared under it.
 */
export function useOpeningTap() {
  const openedBy = lastTap
  const openedIn = held ? presses : -1
  return (event) => {
    const now = Date.now()
    const lifted = presses === openedIn && now - lastTap < DOUBLE_TAP_MS
    if (!lifted && now - openedBy >= DOUBLE_TAP_MS) return
    event.stopPropagation()
    event.preventDefault()
  }
}
