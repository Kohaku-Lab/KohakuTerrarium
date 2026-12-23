const DOUBLE_TAP_MS = 500

let lastTap = -Infinity
if (typeof window !== "undefined")
  window.addEventListener("pointerup", () => (lastTap = Date.now()), {
    capture: true,
    passive: true,
  })

/**
 * For a view that opens over the screen: a handler for its captured clicks
 * that drops those which still belong to the tap that opened it, so that the
 * second half of a double tap never presses what appeared under the finger.
 */
export function useOpeningTap() {
  const openedBy = lastTap
  return (event) => {
    if (Date.now() - openedBy >= DOUBLE_TAP_MS) return
    event.stopPropagation()
    event.preventDefault()
  }
}
