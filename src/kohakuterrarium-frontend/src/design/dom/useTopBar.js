import { onBeforeUnmount, onUpdated, watch } from "vue"

import { useTopEdge } from "@/design/dom/useTopEdge"
import { paintTopEdge } from "@/platform/device/topEdge"

// The page starts below the bars: `#app` keeps this much free at the top.
const HEIGHT = "--kt-top-bar"
const heights = new Map()

function apply() {
  const { style } = document.documentElement
  if (heights.size) style.setProperty(HEIGHT, `${Math.max(...heights.values())}px`)
  else style.removeProperty(HEIGHT)
}

/** Keep room at the top of the page for a bar while its element is there. */
export function useTopBar(bar) {
  const me = Symbol("bar")
  let observer = null

  function follow(element) {
    observer?.disconnect()
    observer = null
    heights.delete(me)
    if (element) {
      const measure = () => {
        heights.set(me, element.offsetHeight)
        apply()
      }
      measure()
      if (typeof ResizeObserver === "undefined") return
      observer = new ResizeObserver(measure)
      observer.observe(element)
    } else apply()
  }

  watch(bar, follow, { flush: "post" })
  useTopEdge(bar)
  onUpdated(paintTopEdge)
  onBeforeUnmount(() => follow(null))
}
