/**
 * Whether the session bar has room for the label of every tab beside the whole
 * session name and `more`, what else needs so many rem there. Folded labels stay in the page with no width, so what they need
 * is still known, and what is wanted is the same whether they are folded or not.
 * Measured again when the bar or a part of it resizes.
 */

import { onBeforeUnmount, ref, watch } from "vue"

// In rem, as the classes of the bar and the tabs have them.
const TAB = 2.5 // a labelled tab without its sign and its words
const TAB_GAP = 0.125
const BUTTON = 2.5
const REST = 4.375 // the state mark, the bar's padding and the gaps beside name and tabs
const NAME = 12.625 // the widest the name gets

export function useTabRoom({ bar, name, tabs, more = () => 0 }) {
  const roomy = ref(true)
  let observer = null

  function measure() {
    if (!bar.value || !name.value || !tabs.value || !bar.value.clientWidth) return
    const rem = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16
    const labels = [...tabs.value.querySelectorAll("[data-tab-label]")]
    const words = labels.reduce(
      (sum, label) => sum + label.scrollWidth + 1 + label.previousElementSibling.offsetWidth,
      0,
    )
    const buttons = [...bar.value.children].filter((one) => one.tagName === "BUTTON").length
    const fixed =
      labels.length * TAB + (labels.length - 1) * TAB_GAP + buttons * BUTTON + REST + more()
    const wanted = words + Math.min(name.value.scrollWidth, NAME * rem) + fixed * rem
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
      const parts = new Set([...elements, ...(bar.value?.children || [])])
      for (const element of parts) if (element) observer.observe(element)
    },
    { flush: "post", immediate: true },
  )
  watch(more, measure, { flush: "post" })
  onBeforeUnmount(stop)
  return roomy
}
