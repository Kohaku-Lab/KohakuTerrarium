/**
 * Where the dock of the Chat tab stands: beside the composer, or resting on it where it
 * would cover it. `style` tells the latter as `--kt-v2-dock-floor`, how far the composer
 * reaches up from the bottom of the tab (null beside it). `row` is whether the column
 * keeps a row free of messages for the resting dock.
 *
 * The conversation moves only with what the user does: `row` is decided when the chat gets
 * another width, on `settle()` and, for one that is needed by now, on `take()`. A dock that
 * changes by itself in between floats over the end of the conversation, and one that
 * rests keeps resting.
 *
 * `els`: refs of the tab without the side view (`area`), its first column (`column`), that
 * column's composer (`composer`) and the dock (`dock`). `moved`, a ref, changes where the
 * dock gets another place in the tab. While `opens()`, no conversation is there to be moved.
 */

import { computed, onBeforeUnmount, ref, watch } from "vue"

export function useDockRest({ area, column, composer, dock }, { moved, opens = () => false }) {
  const floor = ref(0)
  const row = ref(false)
  let rests = false
  let width = ""

  function measure(anew = false) {
    const [host, box, slot] = [area.value, composer.value, dock.value]
    if (host?.isConnected === false) return
    const wide = `${column.value?.offsetWidth} ${box?.offsetWidth}`
    const covers = !!host && !!box && !!slot && overlapsHorizontally(box, slot)
    if (anew || opens() || !box || !slot || wide !== width) row.value = rests = covers
    else rests ||= covers
    width = wide
    floor.value = rests ? Math.max(0, Math.ceil(reachFromBottom(host, box))) : 0
  }
  const settle = () => measure(true)
  const take = () => (row.value = rests)

  let observer = null
  const stop = () => observer?.disconnect()
  watch(
    [area, column, composer, dock],
    (els) => {
      stop()
      settle()
      if (typeof ResizeObserver === "undefined") return
      observer = new ResizeObserver(() => measure())
      for (const el of els) if (el) observer.observe(el)
    },
    { flush: "post", immediate: true },
  )
  watch(moved, settle, { flush: "post" })
  onBeforeUnmount(stop)

  const style = computed(() =>
    floor.value > 0 ? { "--kt-v2-dock-floor": `${floor.value}px` } : null,
  )
  return { style, floor, row, settle, take }
}

/** How far `el` reaches up from the bottom of `host`, in layout px. */
export function reachFromBottom(host, el) {
  const box = host.getBoundingClientRect()
  // Rects are zoomed px under the UI zoom (CSS `zoom` on <html>).
  const layout = host.offsetHeight
  const zoomed = layout > 0 && box.height > 0 && Math.abs(box.height - layout) > 1
  const reach = box.bottom - el.getBoundingClientRect().top
  return zoomed ? (reach * layout) / box.height : reach
}

function overlapsHorizontally(el, other) {
  const a = el.getBoundingClientRect()
  const b = other.getBoundingClientRect()
  return a.left < b.right && b.left < a.right
}
