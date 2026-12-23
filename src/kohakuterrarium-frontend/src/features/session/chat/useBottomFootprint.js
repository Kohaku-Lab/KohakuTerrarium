/**
 * How far an element reaches up from the bottom edge of its host, as a
 * CSS custom property: `{ [name]: "<px>px" }`, or null while either element
 * is absent or the element does not reach above the host's bottom. Re-measured
 * when the host or the element resizes. The chat tab publishes the dock's
 * footprint as `--kt-dock-clearance` and the chat column its composer's as
 * `--kt-v2-composer-height`; the transcript pads its tail by the difference.
 * Options: `moved`, a ref that changes when the element moves without resizing
 * (the dock lifted onto the composer), re-measures then too; `beside`, an
 * element ref, counts the footprint only while the element spans part of that
 * element's width (the composer under the dock).
 */

import { computed, onBeforeUnmount, ref, watch } from "vue"

export function useBottomFootprint(hostEl, el, name, { moved = null, beside = null } = {}) {
  const footprint = ref(0)
  let observer = null

  function measure() {
    const host = hostEl.value
    const target = el.value
    if (!host || !target || (beside && !overlapsHorizontally(target, beside.value))) {
      footprint.value = 0
      return
    }
    const box = host.getBoundingClientRect()
    // Rects are zoomed px under the UI zoom (CSS `zoom` on <html>); publish CSS px.
    const layout = host.offsetHeight
    const zoomed = layout > 0 && box.height > 0 && Math.abs(box.height - layout) > 1
    const reach = box.bottom - target.getBoundingClientRect().top
    footprint.value = Math.max(0, Math.ceil(zoomed ? (reach * layout) / box.height : reach))
  }

  function stop() {
    observer?.disconnect()
    observer = null
  }

  watch(
    [hostEl, el, () => beside?.value],
    ([host, target, other]) => {
      stop()
      measure()
      if (!host || !target || typeof ResizeObserver === "undefined") return
      observer = new ResizeObserver(measure)
      observer.observe(host)
      observer.observe(target)
      if (other) observer.observe(other)
    },
    { flush: "post", immediate: true },
  )
  if (moved) watch(moved, measure, { flush: "post" })
  onBeforeUnmount(stop)

  return computed(() => (footprint.value > 0 ? { [name]: `${footprint.value}px` } : null))
}

function overlapsHorizontally(el, other) {
  if (!other) return false
  const a = el.getBoundingClientRect()
  const b = other.getBoundingClientRect()
  return a.left < b.right && b.left < a.right
}
