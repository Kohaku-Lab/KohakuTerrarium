import { onBeforeUnmount, ref, watch } from "vue"

import { ownPx } from "@/platform/device/pageZoom"

/** How far the list has to come down, in px, before letting go starts the refresh. */
export const PULL = 56
const FURTHEST = 88
const DRAG = 0.5

/**
 * Pull a list down at its top to read it again. `scroller` is the scrolling
 * element, `refresh` returns a promise. `pulled` is how far the list is down,
 * `busy` while the refresh runs. Only a finger pulls; sideways and upward
 * moves, and any move below the top, scroll as always. The scroller has
 * `overscroll-behavior: none`, for a browser may not let its moves be stopped.
 */
export function usePullDown(scroller, refresh) {
  const pulled = ref(0)
  const busy = ref(false)
  let from = null
  let pulling = false

  function onStart(event) {
    pulling = false
    const [touch, second] = event.touches
    const free = !second && !busy.value && event.currentTarget.scrollTop <= 0
    from = free ? { x: touch.clientX, y: touch.clientY } : null
  }

  function onMove(event) {
    if (!from) return
    const across = event.touches[0].clientX - from.x
    const down = event.touches[0].clientY - from.y
    if (!pulling && !across && !down) return
    const scrolled = event.currentTarget.scrollTop > 0
    if (scrolled || (!pulling && down <= Math.abs(across))) {
      from = null
      pulling = false
      pulled.value = 0
      return
    }
    pulling = true
    if (event.cancelable) event.preventDefault()
    pulled.value = Math.min(FURTHEST, Math.max(0, ownPx(down) * DRAG))
  }

  async function onEnd(event) {
    const far = pulling && event.type === "touchend" && pulled.value >= PULL
    from = null
    pulling = false
    if (busy.value) return
    pulled.value = far ? PULL : 0
    if (!far) return
    busy.value = true
    try {
      await refresh()
    } finally {
      busy.value = false
      pulled.value = 0
    }
  }

  const listeners = { touchstart: onStart, touchmove: onMove, touchend: onEnd, touchcancel: onEnd }
  const each = (el, call) => {
    for (const [type, listener] of Object.entries(listeners)) {
      el?.[call](type, listener, { passive: type !== "touchmove" })
    }
  }
  const stop = watch(
    scroller,
    (el, before) => {
      each(before, "removeEventListener")
      each(el, "addEventListener")
    },
    { immediate: true, flush: "post" },
  )
  onBeforeUnmount(() => {
    stop()
    each(scroller.value, "removeEventListener")
  })

  return { pulled, busy }
}
