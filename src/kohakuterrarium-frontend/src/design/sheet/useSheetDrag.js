import { onScopeDispose, ref } from "vue"

import { holdPointer } from "@/design/dom/holdPointer"
import { ownPx } from "@/platform/device/pageZoom"

const CLOSE_DISTANCE = 96
const CLOSE_SPEED = 0.6 // px per ms

/** Pulling a sheet down by its handle: `offset` follows the finger, and far or fast enough calls `close`. */
export function useSheetDrag(close) {
  const offset = ref(0)
  const dragging = ref(false)
  let letGo = () => {}
  onScopeDispose(() => letGo())

  function start(event) {
    if (event.button > 0 || event.target.closest?.("button, a, input")) return
    const from = { y: event.clientY, at: event.timeStamp }
    letGo()
    dragging.value = true
    letGo = holdPointer(event, {
      move: (now) => (offset.value = Math.max(0, ownPx(now.clientY - from.y))),
      end(last) {
        const speed = offset.value / Math.max(1, last.timeStamp - from.at)
        const far = offset.value > CLOSE_DISTANCE || speed > CLOSE_SPEED
        dragging.value = false
        offset.value = 0
        if (far && last.type !== "pointercancel") close()
      },
    })
  }

  return { offset, dragging, start }
}
