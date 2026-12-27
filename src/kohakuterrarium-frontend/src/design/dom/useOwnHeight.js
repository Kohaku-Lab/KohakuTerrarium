import { onBeforeUnmount, ref, toValue, watch } from "vue"

/** The height of `el`, a ref or a getter, as it is laid out, whatever the page around it is zoomed to; 0 without it. */
export function useOwnHeight(el) {
  const height = ref(0)
  let sizes = null
  const measure = () => (height.value = toValue(el)?.offsetHeight || 0)
  watch(
    () => toValue(el),
    (now) => {
      sizes?.disconnect()
      measure()
      if (!now || typeof ResizeObserver === "undefined") return
      sizes = new ResizeObserver(measure)
      sizes.observe(now)
    },
    { flush: "post", immediate: true },
  )
  onBeforeUnmount(() => sizes?.disconnect())
  return height
}
