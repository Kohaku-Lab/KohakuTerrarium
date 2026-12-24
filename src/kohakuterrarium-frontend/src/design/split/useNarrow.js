/**
 * Whether an element is narrower than `rem`, and again whenever it resizes.
 * In a split pane a page gets a part of the window, so the window's width says
 * little there. `target` is a ref or a getter; an element that is not on the
 * page has no width, and its last answer stays.
 */

import { onBeforeUnmount, ref, toValue, watch } from "vue"

export function useNarrow(target, rem) {
  const narrow = ref(false)
  let observer = null

  function measure() {
    const width = toValue(target)?.clientWidth
    if (!width) return
    const px = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16
    narrow.value = width < rem * px
  }

  watch(
    () => toValue(target),
    (el) => {
      observer?.disconnect()
      measure()
      if (!el || typeof ResizeObserver === "undefined") return
      observer = new ResizeObserver(measure)
      observer.observe(el)
    },
    { flush: "post", immediate: true },
  )
  onBeforeUnmount(() => observer?.disconnect())
  return narrow
}
