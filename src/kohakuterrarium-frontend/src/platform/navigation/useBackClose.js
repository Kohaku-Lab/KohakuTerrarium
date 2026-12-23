import { onActivated, onBeforeUnmount, onDeactivated, toValue, watch } from "vue"

import { closeOverlay, openOverlay } from "@/platform/navigation/touchHistory"

/**
 * Let the browser's Back call `close` while the component is mounted and
 * shown, or only while `isOpen` (a ref or getter) is true when given.
 * `levels` (a number, ref or getter) says how many Back presses it takes to
 * leave: a sheet opened from another one has two.
 */
export function useBackClose(close, isOpen = true, levels = 1) {
  const overlay = { close, levels: 1 }
  let shown = true
  const update = () => {
    overlay.levels = Math.max(1, toValue(levels))
    if (shown && toValue(isOpen)) openOverlay(overlay)
    else closeOverlay(overlay)
  }
  watch([() => Boolean(toValue(isOpen)), () => toValue(levels)], update, { immediate: true })
  onActivated(() => {
    shown = true
    update()
  })
  onDeactivated(() => {
    shown = false
    update()
  })
  onBeforeUnmount(() => closeOverlay(overlay))
}
