/**
 * How far an element reaches up from the bottom edge of its host, as a
 * CSS custom property: `{ [name]: "<px>px" }`, or null while either element
 * is absent or the element does not reach above the host's bottom. A host that is
 * kept out of sight keeps it. Re-measured
 * when the host or the element resizes, or when `moved`, a ref, changes. With
 * `beside`, an element ref, it
 * counts only while the element spans part of that element's width: the chat
 * tab publishes the composer's as `--kt-v2-dock-floor` where the dock would
 * cover it.
 */

import { computed, onBeforeUnmount, ref, watch } from "vue"

export function useBottomFootprint(hostEl, el, name, { beside = null, moved = null } = {}) {
  const footprint = ref(0)
  let observer = null

  function measure() {
    const host = hostEl.value
    const target = el.value
    if (host?.isConnected === false) return
    if (!host || !target || (beside && !overlapsHorizontally(target, beside.value))) {
      footprint.value = 0
      return
    }
    footprint.value = Math.max(0, Math.ceil(reachFromBottom(host, target)))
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

/** How far `el` reaches up from the bottom of `host`, in layout px. */
export function reachFromBottom(host, el) {
  const box = host.getBoundingClientRect()
  // Rects are zoomed px under the UI zoom (CSS `zoom` on <html>).
  const layout = host.offsetHeight
  const zoomed = layout > 0 && box.height > 0 && Math.abs(box.height - layout) > 1
  const reach = box.bottom - el.getBoundingClientRect().top
  return zoomed ? (reach * layout) / box.height : reach
}

function overlapsHorizontally(el, other) {
  if (!other) return false
  const a = el.getBoundingClientRect()
  const b = other.getBoundingClientRect()
  return a.left < b.right && b.left < a.right
}
