/** Where the pointer is, for figures that let it go through them. */

import { stir } from "@/features/looks/figure/clock"

const TAP_MS = 300
const TAP_PX = 10
const CONTROLS =
  "a, button, input, textarea, select, summary, label, [role=button], [role=tab], [role=menuitem], [contenteditable=true], :has(> .kt-row-button)"
const tapped = new Set()
let down = null

/** `at` is `{x, y}` of a mouse or pen, null while it is away; `held` whether a button is pressed; `moves` counts the changes. */
export const pointer = { at: null, held: false, moves: 0 }

function goes(at, held = false) {
  pointer.at = at
  pointer.held = held
  pointer.moves++
  stir()
}
function moved({ pointerType, buttons, clientX: x, clientY: y }) {
  if (pointerType !== "touch") goes({ x, y }, buttons > 0)
}
const left = ({ relatedTarget }) => relatedTarget || goes(null)
function pressed({ pointerType, isPrimary, target, clientX: x, clientY: y, timeStamp }) {
  const free = pointerType === "touch" && isPrimary && !target.closest?.(CONTROLS)
  down = free ? { x, y, since: timeStamp } : null
}
function released({ clientX: x, clientY: y, timeStamp }) {
  if (down && timeStamp - down.since < TAP_MS && Math.hypot(x - down.x, y - down.y) < TAP_PX)
    for (const tell of tapped) tell({ x, y })
  down = null
}
const LISTENERS = {
  pointermove: moved,
  pointerout: left,
  pointerdown: pressed,
  pointerup: released,
}

/** Follow the pointer, and call `onTap({x, y})` for a tap on no control, until the returned function is called. */
export function followPointer(onTap) {
  if (!tapped.size)
    for (const [name, hear] of Object.entries(LISTENERS))
      window.addEventListener(name, hear, { capture: true, passive: true })
  tapped.add(onTap)
  return () => {
    tapped.delete(onTap)
    if (tapped.size) return
    for (const [name, hear] of Object.entries(LISTENERS))
      window.removeEventListener(name, hear, { capture: true })
    pointer.at = null
  }
}
