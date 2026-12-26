import { onMounted, toValue, watch } from "vue"

import { openLayer } from "@/platform/keyboard/focus/layers"
import { openedFrom } from "@/platform/keyboard/focus/stops"

/** Calls `close` for a press beside `el`; the control it was opened from closes it itself. */
function onPressBeside(el, close) {
  const opener = openedFrom(document.activeElement)
  const inside = (target) =>
    el.contains(target) || (opener !== document.body && opener?.contains(target))
  const press = ({ target }) => inside(target) || close()
  document.addEventListener("pointerdown", press, true)
  return () => document.removeEventListener("pointerdown", press, true)
}

/**
 * Makes the element of the ref `el` a layer over the page while it is there and `active`
 * (a ref or getter): see `platform/keyboard/focus/layers.js`. `close` is what Escape does;
 * `menu`, or a function of the element, says whether the first row gets the focus. A `page`
 * covers the page as a dialog does, except what `beside` selects, and keeps no keys. A `list`
 * without a backdrop of its own is also closed by a press beside it.
 */
export function useLayer(
  el,
  { close, menu = false, active = true, page = false, beside, list = false } = {},
) {
  onMounted(() =>
    watch(
      [el, () => Boolean(toValue(active))],
      ([element, on], _, onCleanup) => {
        if (!element || !on) return
        const rows = typeof menu === "function" ? menu(element) : menu
        const escape = close && (() => close())
        if (list) onCleanup(onPressBeside(element, close))
        onCleanup(openLayer({ el: element, close: escape, menu: rows, page, beside }))
      },
      { flush: "sync", immediate: true },
    ),
  )
}
