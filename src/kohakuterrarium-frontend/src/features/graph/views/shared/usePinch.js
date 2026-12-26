/**
 * Two fingers on the canvas zoom and move it, wherever they come down: Vue Flow
 * passes over fingers on a node or a port, which cover much of a full graph.
 */

import { onBeforeUnmount, onMounted } from "vue"

import { ownPx } from "@/platform/device/pageZoom"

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
  // What the fingers came down on: a finger is told to that alone once it has left the page, as words do while they are written.
  let touched = []
  const clamp = (zoom) => Math.max(limits.min, Math.min(limits.max, zoom))

  function pointsOf(event) {
    const { left, top } = el.value.getBoundingClientRect()
    return [...event.touches]
      .slice(0, 2)
      .map((touch) => ({ x: ownPx(touch.clientX - left), y: ownPx(touch.clientY - top) }))
  }

  function take(event) {
    event.stopPropagation()
    if (event.cancelable) event.preventDefault()
  }

  function onStart(event) {
    if (event.touches.length < 2) return letGo()
    take(event)
    if (pinch) return
    pinch = { points: pointsOf(event), viewport: getViewport() }
    touched = [...event.touches].map((touch) => touch.target).filter((t) => t !== el.value)
    for (const target of touched) hear(target, "addEventListener", FOLLOWS)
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
    if (!event.touches.length) letGo()
  }

  function letGo() {
    pinch = null
    for (const target of touched) hear(target, "removeEventListener", FOLLOWS)
    touched = []
  }

  const FOLLOWS = { touchmove: onMove, touchend: onEnd, touchcancel: onEnd }
  const HEARS = { touchstart: onStart, ...FOLLOWS }
  function hear(target, does, events) {
    for (const [name, heard] of Object.entries(events))
      target?.[does](name, heard, { capture: true, passive: false })
  }
  onMounted(() => hear(el.value, "addEventListener", HEARS))
  onBeforeUnmount(() => {
    letGo()
    hear(el.value, "removeEventListener", HEARS)
  })
}
