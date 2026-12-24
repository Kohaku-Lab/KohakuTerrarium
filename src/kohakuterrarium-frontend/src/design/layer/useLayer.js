import { onMounted, toValue, watch } from "vue"

import { openLayer } from "@/platform/keyboard/focus/layers"

/**
 * Makes the element of the ref `el` a layer over the page while it is there and `active`
 * (a ref or getter): see `platform/keyboard/focus/layers.js`. `close` is what Escape does;
 * `menu`, or a function of the element, says whether the first row gets the focus.
 */
export function useLayer(el, { close, menu = false, active = true } = {}) {
  onMounted(() =>
    watch(
      [el, () => Boolean(toValue(active))],
      ([element, on], _, onCleanup) => {
        if (!element || !on) return
        const rows = typeof menu === "function" ? menu(element) : menu
        onCleanup(openLayer({ el: element, close: close && (() => close()), menu: rows }))
      },
      { flush: "sync", immediate: true },
    ),
  )
}
