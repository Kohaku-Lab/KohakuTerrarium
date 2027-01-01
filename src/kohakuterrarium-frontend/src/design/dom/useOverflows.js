import { onBeforeUnmount, ref, toValue, watch } from "vue"

/** Whether the scrolling box `el`, a ref or a getter, holds more than it shows. */
export function useOverflows(el) {
  const overflows = ref(false)
  let sizes = null
  watch(
    () => toValue(el),
    (now) => {
      sizes?.disconnect()
      const measure = () => (overflows.value = !!now && now.scrollHeight > now.clientHeight + 1)
      measure()
      if (!now || typeof ResizeObserver === "undefined") return
      sizes = new ResizeObserver(measure)
      sizes.observe(now)
      for (const child of now.children) sizes.observe(child)
    },
    { flush: "post", immediate: true },
  )
  onBeforeUnmount(() => sizes?.disconnect())
  return overflows
}
