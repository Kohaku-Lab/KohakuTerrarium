import { nextTick, onBeforeUnmount, ref } from "vue"

import { holdPointer } from "@/design/dom/holdPointer"
import { swallowClick } from "@/platform/navigation/swallowClick"

/** Less than this is a click with an unsteady hand. */
const START_PX = 5
/** So near its edge a list scrolls while a row is dragged. */
const EDGE_PX = 28
const SCROLL_PX_PER_MS = 0.5

/** `ids` with `id` standing before `next`, or at the end when that is "". */
export function movedBefore(ids, id, next) {
  const others = ids.filter((one) => one !== id)
  const at = next ? others.indexOf(next) : others.length
  return [...others.slice(0, at), id, ...others.slice(at)]
}

function scrollerOf(element) {
  for (let box = element; box; box = box.parentElement)
    if (/auto|scroll/.test(getComputedStyle(box).overflowY)) return box
  return null
}

/**
 * Lets the user arrange the rows of a list: with the mouse, and with Alt+Up and Alt+Down.
 * A finger keeps what it does on a row.
 *
 * `ids()` are the rows as they stand and `reorder(ids, id)` takes them as they are to
 * stand, with the one that moved. Each row binds `row(id)`; `line(id)` says on which side of it
 * the dragged one would stand ("before", "after" or ""). Escape takes a drag back.
 */
export function useDragOrder({ ids, reorder, enabled = () => true }) {
  const dragged = ref("")
  // The row it would stand before, "" for the end, null while it would stay where it is.
  const next = ref(null)
  let letGo = () => {}

  const isField = (event) => !!event.target.closest?.("input, textarea")

  function onPointerdown(down, id) {
    if (down.button !== 0 || down.pointerType !== "mouse" || isField(down) || !enabled()) return
    const row = down.currentTarget
    const waiting = new AbortController()
    const own = { signal: waiting.signal, capture: true }
    const stop = () => waiting.abort()
    const move = (event) => {
      if (Math.hypot(event.clientX - down.clientX, event.clientY - down.clientY) < START_PX) return
      stop()
      begin(row, id, down.pointerId, event.clientY)
    }
    window.addEventListener("pointermove", move, own)
    for (const end of ["pointerup", "pointercancel"]) window.addEventListener(end, stop, own)
    for (const native of ["dragstart", "selectstart"])
      window.addEventListener(native, (event) => event.preventDefault(), own)
    letGo = stop
  }

  function begin(row, id, pointerId, from) {
    const list = row.parentElement
    const box = scrollerOf(list)
    let y = from
    let frame = 0
    let last = performance.now()

    function aim() {
      const rows = [...list.children].filter((one) => one.dataset.orderRow)
      const below = rows.find((one) => {
        const { top, height } = one.getBoundingClientRect()
        return y < top + height / 2
      })
      const to = below?.dataset.orderRow ?? ""
      const now = ids()
      const stays = to === id || to === (now[now.indexOf(id) + 1] ?? "")
      next.value = stays || !now.includes(id) ? null : to
    }
    function roll(time) {
      const { top, bottom } = box.getBoundingClientRect()
      const way = y < top + EDGE_PX ? -1 : y > bottom - EDGE_PX ? 1 : 0
      if (way) {
        box.scrollTop += way * (time - last) * SCROLL_PX_PER_MS
        aim()
      }
      last = time
      frame = requestAnimationFrame(roll)
    }
    function onKey(event) {
      if (event.key !== "Escape") return
      event.preventDefault()
      event.stopImmediatePropagation()
      letGo()
    }

    const release = holdPointer(
      { pointerId, currentTarget: row },
      {
        move: (event) => {
          y = event.clientY
          aim()
        },
        end: (event) => {
          const to = next.value
          letGo()
          if (event.type === "pointerup" && to !== null && ids().includes(id))
            reorder(movedBefore(ids(), id, to), id)
        },
      },
    )
    letGo = () => {
      release()
      cancelAnimationFrame(frame)
      window.removeEventListener("keydown", onKey, true)
      window.removeEventListener("blur", letGo)
      dragged.value = ""
      next.value = null
      letGo = () => {}
    }
    window.addEventListener("keydown", onKey, true)
    window.addEventListener("blur", letGo)
    swallowClick()
    dragged.value = id
    aim()
    if (box) frame = requestAnimationFrame(roll)
  }

  function onKeydown(event, id) {
    const by = { ArrowUp: -1, ArrowDown: 1 }[event.key]
    if (!by || !event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
    if (isField(event) || !enabled()) return
    event.preventDefault()
    event.stopPropagation()
    const now = ids()
    const to = now.indexOf(id) + by
    if (to < 0 || to >= now.length) return
    const focused = document.activeElement
    reorder(movedBefore(now, id, now[by < 0 ? to : to + 1] ?? ""), id)
    // A row that changes its place in the page loses the focus.
    void nextTick(() => focused?.isConnected && focused.focus())
  }

  onBeforeUnmount(() => letGo())

  return {
    dragged,
    line(id) {
      if (next.value === null) return ""
      if (next.value === id) return "before"
      return next.value === "" && ids().at(-1) === id ? "after" : ""
    },
    row: (id) => ({
      "data-order-row": id,
      onPointerdown: (event) => onPointerdown(event, id),
      onKeydown: (event) => onKeydown(event, id),
    }),
  }
}
