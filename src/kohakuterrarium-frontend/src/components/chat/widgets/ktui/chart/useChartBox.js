import { onBeforeUnmount, ref, watch } from "vue"

const FALLBACK_WIDTH = 480

/** `box` for the element a chart is drawn in and `width`, its real width in pixels. */
export function useChartBox() {
  const box = ref(null)
  const width = ref(FALLBACK_WIDTH)
  let observer = null
  const stop = () => {
    observer?.disconnect()
    observer = null
  }
  watch(
    box,
    (el) => {
      stop()
      if (!el) return
      const measure = () => (width.value = el.clientWidth || width.value)
      measure()
      if (typeof ResizeObserver === "undefined") return
      observer = new ResizeObserver(measure)
      observer.observe(el)
    },
    { flush: "post" },
  )
  onBeforeUnmount(stop)
  return { box, width }
}
