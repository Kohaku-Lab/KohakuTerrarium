import { ref, watch } from "vue"

/** Whether the element in `el` is less than `width` pixels wide now. */
export function useIsNarrow(el, width) {
  const isNarrow = ref(false)
  watch(el, (now, _before, onCleanup) => {
    if (!now || typeof ResizeObserver === "undefined") return
    const measure = () => (isNarrow.value = now.clientWidth > 0 && now.clientWidth < width)
    const sizes = new ResizeObserver(measure)
    sizes.observe(now)
    measure()
    onCleanup(() => sizes.disconnect())
  })
  return isNarrow
}
