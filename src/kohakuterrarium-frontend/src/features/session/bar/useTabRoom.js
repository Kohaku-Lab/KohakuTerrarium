/**
 * Whether the session bar has room for the label of every tab beside the whole
 * session name. Folded labels stay in the page with no width, so what they need
 * is still known. Measured again when the bar, the name or the tabs resize.
 */

import { onBeforeUnmount, ref, watch } from "vue"

// Beside the tabs: the state mark, the gaps, the bar's padding and the stop button.
const REST = 110
// The widest the name gets.
const NAME = 224
const LABEL_GAP = 8

export function useTabRoom({ bar, name, tabs }) {
  const roomy = ref(true)
  let observer = null

  function measure() {
    if (!bar.value || !name.value || !tabs.value || !bar.value.clientWidth) return
    const labels = [...tabs.value.querySelectorAll("[data-tab-label]")]
    const folded = labels.filter((label) => !label.offsetWidth)
    const missing = folded.reduce((sum, label) => sum + label.scrollWidth + LABEL_GAP, 0)
    const wanted = tabs.value.offsetWidth + missing + Math.min(name.value.scrollWidth, NAME) + REST
    roomy.value = wanted <= bar.value.clientWidth
  }

  function stop() {
    observer?.disconnect()
    observer = null
  }

  watch(
    [bar, name, tabs],
    (elements) => {
      stop()
      measure()
      if (typeof ResizeObserver === "undefined") return
      observer = new ResizeObserver(measure)
      for (const element of elements) if (element) observer.observe(element)
    },
    { flush: "post", immediate: true },
  )
  onBeforeUnmount(stop)
  return roomy
}
