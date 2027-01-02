import { onBeforeUnmount, toValue, watch } from "vue"

/** The width of `el` as it is laid out, whatever the graph around it is zoomed to. */
const widthOf = (el) => parseFloat(getComputedStyle(el).width) || 0

/**
 * What gives way in the row `el`, a ref or a getter, in the order of `parts`: each is named in the row's
 * `data-gone` once the row has no room for it, and its own style takes it out of sight.
 */
export function useGiveWay(el, parts) {
  // The room the row wants with nothing gone, with the first part gone, and so on.
  let wants = []
  let height = 0
  let sizes = null
  let changes = null

  const goes = (row, count) => (row.dataset.gone = parts.slice(0, count).join(" "))

  function measure(row) {
    const { position, width } = row.style
    // What is around the row stays as it is meanwhile: a chat above it would be moved.
    const around = row.parentElement
    const { minWidth, minHeight } = around.style
    const now = getComputedStyle(around)
    Object.assign(around.style, { minWidth: now.width, minHeight: now.height })
    Object.assign(row.style, { position: "absolute", width: "max-content" })
    wants = Array.from({ length: parts.length + 1 }, (_, count) => {
      goes(row, count)
      return widthOf(row)
    })
    Object.assign(row.style, { position, width })
    Object.assign(around.style, { minWidth, minHeight })
  }

  function settle(anew) {
    const row = toValue(el)
    if (!row?.clientWidth) return void (wants = [])
    if (anew || !wants.length || row.clientHeight !== height) measure(row)
    const room = widthOf(row)
    const count = wants.findIndex((want) => want <= room)
    goes(row, count < 0 ? parts.length : count)
    height = row.clientHeight
  }

  function stop() {
    sizes?.disconnect()
    changes?.disconnect()
  }

  watch(
    () => toValue(el),
    (row) => {
      stop()
      if (!row || typeof ResizeObserver === "undefined") return
      sizes = new ResizeObserver(() => settle(false))
      sizes.observe(row)
      changes = new MutationObserver(() => settle(true))
      changes.observe(row, { childList: true, characterData: true, subtree: true })
      // The first look comes with its size, once the page is laid out and before it is drawn.
      wants = []
    },
    { flush: "post", immediate: true },
  )
  // Letters of another font are of another width.
  if (document.fonts?.status === "loading") document.fonts.ready.then(() => settle(true))
  onBeforeUnmount(stop)
}
