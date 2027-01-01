import { watch } from "vue"

import { coverTopEdge } from "@/platform/device/topEdge"

/** The element of the ref `el` covers the top of the page while it is there: the clock of an iPhone stands on its colour. */
export function useTopEdge(el) {
  watch(el, (element, _, onCleanup) => element && onCleanup(coverTopEdge(element)), {
    flush: "post",
    immediate: true,
  })
}
