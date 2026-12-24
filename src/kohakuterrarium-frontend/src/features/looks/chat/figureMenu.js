/** A right click, or a finger that stays, on a figure the pointer goes through. */

import { onBeforeUnmount, onMounted } from "vue"

import { contextMenuAnchor } from "@/design/menu/useFloatingMenu"
import { useLongPress } from "@/platform/navigation/useLongPress"

/** Calls `open({x, y})` when one of them meets her; `meets({x, y})` says whether it does. */
export function useFigureMenu(meets, open) {
  // A finger has opened it: the browser's own event for the same finger is no second time.
  let held = false
  const at = ({ clientX: x, clientY: y }) => ({ x, y })
  const press = useLongPress((event) => {
    held = true
    getSelection()?.removeAllRanges()
    open(at(event))
  })
  const hear = {
    pointerdown(event) {
      held = false
      if (event.pointerType === "touch" && meets(at(event))) press.onPointerDown(event)
    },
    pointermove: press.onPointerMove,
    pointerup: press.onPointerUp,
    pointercancel: press.onPointerCancel,
    contextmenu(event) {
      if (!held && !meets(at(event))) return
      event.preventDefault()
      event.stopPropagation()
      press.onPointerCancel()
      if (!held) open(contextMenuAnchor(event))
      held = false
    },
  }
  const each = (act) => Object.entries(hear).forEach(([name, one]) => window[act](name, one, true))
  onMounted(() => each("addEventListener"))
  onBeforeUnmount(() => {
    press.onPointerCancel()
    each("removeEventListener")
  })
}
