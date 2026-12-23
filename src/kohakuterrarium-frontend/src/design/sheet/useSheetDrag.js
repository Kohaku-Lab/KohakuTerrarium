import { ref } from "vue"

const CLOSE_DISTANCE = 96
const CLOSE_SPEED = 0.6 // px per ms

/** Pulling a sheet down by its handle: `offset` follows the finger, and far or fast enough calls `close`. */
export function useSheetDrag(close) {
  const offset = ref(0)
  const dragging = ref(false)
  let from = null

  function start(event) {
    if (event.button > 0 || event.target.closest?.("button, a, input")) return
    from = { y: event.clientY, at: event.timeStamp, id: event.pointerId }
    dragging.value = true
    event.currentTarget.setPointerCapture?.(event.pointerId)
  }

  function move(event) {
    if (event.pointerId !== from?.id) return
    offset.value = Math.max(0, event.clientY - from.y)
  }

  function end(event) {
    if (event.pointerId !== from?.id) return
    const speed = offset.value / Math.max(1, event.timeStamp - from.at)
    const leave =
      event.type !== "pointercancel" && (offset.value > CLOSE_DISTANCE || speed > CLOSE_SPEED)
    from = null
    dragging.value = false
    offset.value = 0
    if (leave) close()
  }

  return { offset, dragging, start, move, end }
}
