import { nextTick, onBeforeUnmount, ref, watch } from "vue"

/**
 * Whether the row `el` has room for the names of its buttons, which it shows only while
 * this is true. `words` are the names: another language is measured anew.
 */
export function useWordsFit(el, words) {
  const fits = ref(true)
  let observer = null

  async function measure() {
    fits.value = true
    await nextTick()
    const row = el.value
    if (row) fits.value = row.scrollWidth <= row.clientWidth
  }

  watch(
    el,
    (row) => {
      observer?.disconnect()
      if (!row) return
      measure()
      if (typeof ResizeObserver === "undefined") return
      observer = new ResizeObserver(measure)
      observer.observe(row)
    },
    { flush: "post", immediate: true },
  )
  watch(words, measure, { flush: "post" })
  // Letters of another font are of another width.
  document.fonts?.ready.then(measure)
  onBeforeUnmount(() => observer?.disconnect())
  return fits
}
