import { byKeys } from "@/platform/keyboard/focus/stops"

const NODE = ".vue-flow__node"
const CHOSEN = `${NODE}.selected, .vue-flow__edge.selected`

/** The head of the node or row that `el` belongs to, for who goes by keys. */
function headOf(el, canvas) {
  const room = el.closest("[data-room]")?.dataset.room
  if (room) return canvas.querySelector(`[data-node="${CSS.escape(room)}"] .kt-row-button`)
  return (
    el.closest(NODE) ||
    el.closest("[data-node]")?.querySelector(".kt-row-button") ||
    canvas.querySelector(CHOSEN)
  )
}

/** Give the canvas around `el`, or by keys the node in it, the keys again, before `el` goes away and takes them with it. */
export function toCanvas(el) {
  const canvas = el.closest(".kt-graph-surface")?.querySelector(".kt-graph-canvas, .kt-bus")
  const to = (canvas && byKeys() && headOf(el, canvas)) || canvas
  to?.focus({ preventScroll: true })
}
