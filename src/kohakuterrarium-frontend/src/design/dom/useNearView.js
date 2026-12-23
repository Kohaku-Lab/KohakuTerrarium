import { onBeforeUnmount, ref, watch } from "vue"

/**
 * Whether `target` is inside `scroller`, or within `margin` px above or
 * below it. Without an IntersectionObserver everything counts as near.
 */
export function useNearView(target, scroller, { margin = 240 } = {}) {
  const supported = typeof IntersectionObserver !== "undefined"
  const near = ref(!supported)
  let observer = null

  function stop() {
    observer?.disconnect()
    observer = null
  }

  if (supported) {
    watch(
      [target, scroller],
      ([el, root]) => {
        stop()
        if (!el || !root) return
        observer = new IntersectionObserver(
          (entries) => {
            near.value = entries[entries.length - 1].isIntersecting
          },
          { root, rootMargin: `${margin}px 0px` },
        )
        observer.observe(el)
      },
      { immediate: true, flush: "post" },
    )
  }
  onBeforeUnmount(stop)
  return near
}
