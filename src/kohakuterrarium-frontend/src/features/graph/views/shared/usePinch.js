/**
 * Two fingers on the canvas zoom and move it, wherever they come down: Vue Flow
 * passes over fingers on a node or a port, which cover much of a full graph.
 */

import { onBeforeUnmount, onMounted } from "vue"

/** The viewport `from` ({x, y, zoom}) after two points `before` went to `now`; `clamp` keeps the zoom in its limits. */
export function pinched(from, before, now, clamp = (zoom) => zoom) {
  const middle = ([a, b]) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 })
  const apart = ([a, b]) => Math.hypot(a.x - b.x, a.y - b.y) || 1
  const zoom = clamp((from.zoom * apart(now)) / apart(before))
  const [was, is] = [middle(before), middle(now)]
  const grown = zoom / from.zoom
  return { x: is.x - (was.x - from.x) * grown, y: is.y - (was.y - from.y) * grown, zoom }
}

/**
 * @param el           ref to the canvas element
 * @param getViewport  () => {x, y, zoom}
 * @param setViewport  (viewport) => void
 * @param limits       {min, max} of the zoom
 * @param began        () => void: the first finger alone meant something else, which ends here
 */
export function usePinch({ el, getViewport, setViewport, limits, began }) {
  // The two fingers and the viewport they began with; `over` once one of them has left.
  let pinch = null
  const clamp = (zoom) => Math.max(limits.min, Math.min(limits.max, zoom))

  function pointsOf(event) {
    const { left, top } = el.value.getBoundingClientRect()
    return [...event.touches]
      .slice(0, 2)
      .map((touch) => ({ x: touch.clientX - left, y: touch.clientY - top }))
  }

  function take(event) {
    event.stopPropagation()
    if (event.cancelable) event.preventDefault()
  }

  function onStart(event) {
    if (event.touches.length < 2) {
      pinch = null
      return
    }
    take(event)
    if (pinch) return
    pinch = { points: pointsOf(event), viewport: getViewport() }
    began()
  }

  function onMove(event) {
    if (!pinch) return
    take(event)
    if (!pinch.over) setViewport(pinched(pinch.viewport, pinch.points, pointsOf(event), clamp))
  }

  function onEnd(event) {
    if (!pinch) return
    pinch.over = true
    if (!event.touches.length) pinch = null
  }

  const HEARS = { touchstart: onStart, touchmove: onMove, touchend: onEnd, touchcancel: onEnd }
  const each = (does) => {
    for (const [name, hear] of Object.entries(HEARS))
      el.value?.[does](name, hear, { capture: true, passive: false })
  }
  onMounted(() => each("addEventListener"))
  onBeforeUnmount(() => each("removeEventListener"))
}
