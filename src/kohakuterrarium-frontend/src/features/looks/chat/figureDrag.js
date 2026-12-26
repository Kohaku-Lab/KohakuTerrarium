/** A mouse or a finger that takes a figure the pointer goes through, and carries her along. */

import { onBeforeUnmount, onMounted } from "vue"

import { holdPointer } from "@/design/dom/holdPointer"

// A hand that moves less has clicked.
const MOUSE_PX = 4
// Before a browser takes the finger for a scroll.
const FINGER_PX = 6
const CONTROLS = "a, button, input, textarea, select, [role=button], [contenteditable=true]"

/**
 * `meets({x, y})` says whether a point lies on her, `grip()` gives the element that holds the
 * pointer, `start(x)`, `move(x)` and `end(taken)` tell of the drag; it was not `taken` when it was
 * broken off. A finger that goes up or down scrolls what lies behind her. Returns `stop`.
 */
export function useFigureDrag({ meets, grip, start, move, end }) {
  let down = null
  let letGo = null

  function forget() {
    down = null
    for (const name of ["selectstart", "dragstart"]) window.removeEventListener(name, refuse, true)
  }
  const refuse = (event) => event.preventDefault()

  function stop() {
    forget()
    letGo?.()
    letGo = null
  }

  function begin() {
    const { pointerId, x } = down
    forget()
    getSelection()?.removeAllRanges()
    start(x)
    const over = (event) => {
      letGo = null
      end(event.type === "pointerup")
    }
    letGo = holdPointer(
      { pointerId, currentTarget: grip() },
      { move: ({ clientX }) => move(clientX), end: over },
    )
  }

  function pressed(event) {
    const { pointerType, pointerId, button, isPrimary, target, clientX: x, clientY: y } = event
    forget()
    if (letGo || !isPrimary || button > 0 || target.closest?.(CONTROLS) || !meets({ x, y })) return
    down = { pointerId, x, y, finger: pointerType === "touch" }
    if (!down.finger)
      for (const name of ["selectstart", "dragstart"]) window.addEventListener(name, refuse, true)
  }
  function moved({ pointerId, clientX, clientY }) {
    if (!down || down.finger || pointerId !== down.pointerId) return
    if (Math.hypot(clientX - down.x, clientY - down.y) > MOUSE_PX) begin()
  }
  function fingerMoved(event) {
    // While she is carried the conversation behind her does not hear of the finger.
    if (letGo) return event.stopPropagation()
    if (!down?.finger) return
    const [{ clientX, clientY }] = event.touches
    const [across, along] = [Math.abs(clientX - down.x), Math.abs(clientY - down.y)]
    if (Math.max(across, along) <= FINGER_PX) return
    if (event.touches.length > 1 || along >= across) return forget()
    begin()
    event.preventDefault()
    event.stopPropagation()
  }

  const LISTENERS = {
    pointerdown: pressed,
    pointermove: moved,
    pointerup: forget,
    pointercancel: forget,
    touchmove: fingerMoved,
  }
  const how = { capture: true, passive: false }
  onMounted(() => {
    for (const [name, hear] of Object.entries(LISTENERS)) window.addEventListener(name, hear, how)
  })
  onBeforeUnmount(() => {
    stop()
    for (const [name, hear] of Object.entries(LISTENERS))
      window.removeEventListener(name, hear, how)
  })
  return stop
}
