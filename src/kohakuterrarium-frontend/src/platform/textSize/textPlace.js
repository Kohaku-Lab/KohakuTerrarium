/**
 * `v-text-place="'files'"` on the pane of a place: ctrl+wheel over it, and ctrl with
 * plus, minus or 0 while the pointer or the focus is in it, change the size of its text.
 * Of two places, one with the pointer and one with the focus, the one used last counts.
 * Without a name the pane is none, as while it shows a picture.
 */

import { resetTextSize, resizeText } from "@/platform/textSize/sizes"

// A notch of a mouse wheel is more than this; a pinch on a touchpad adds up to it.
const NOTCH_PX = 40
const LINE_PX = 40

const panes = new Map()
const inside = { pointer: null, focus: null }
let last = "focus"
let turned = 0

const withCtrl = (event) => (event.ctrlKey || event.metaKey) && !event.altKey

/** The innermost place around `target`, as its element. */
function paneOf(target) {
  for (let el = target; el; el = el.parentElement) if (panes.get(el)) return el
  return null
}

const enter = (event) => {
  const pane = paneOf(event.target)
  if (pane === inside.pointer) return
  inside.pointer = pane
  if (pane) last = "pointer"
}
const leave = (event) => !event.relatedTarget && (inside.pointer = null)
const press = (event) => paneOf(event.target) && (last = "pointer")
const focus = (event) => {
  inside.focus = paneOf(event.target)
  if (inside.focus) last = "focus"
}
const blur = (event) => !event.relatedTarget && (inside.focus = null)

function onWheel(event) {
  if (!withCtrl(event) || event.defaultPrevented) return
  const pane = paneOf(event.target)
  if (!pane) return
  event.preventDefault()
  event.stopPropagation()
  const by = event.deltaY * (event.deltaMode === 1 ? LINE_PX : 1)
  turned = turned * by < 0 ? by : turned + by
  if (Math.abs(turned) < NOTCH_PX) return
  resizeText(panes.get(pane), turned < 0 ? 1 : -1)
  turned = 0
}

const RESIZES = { "+": 1, "=": 1, "-": -1, _: -1 }

function onKey(event) {
  if (!withCtrl(event)) {
    if (inside.focus && event.key.length === 1) last = "focus"
    return
  }
  const other = last === "focus" ? "pointer" : "focus"
  const place = panes.get(inside[last]) || panes.get(inside[other])
  const by = RESIZES[event.key]
  // Ctrl+Shift+0 is the zoom of the whole page.
  if (!place || (!by && (event.key !== "0" || event.shiftKey))) return
  event.preventDefault()
  event.stopPropagation()
  if (by) resizeText(place, by)
  else resetTextSize(place)
}

const ON_PAGE = [
  ["pointerover", enter],
  ["pointerout", leave],
  ["pointerdown", press],
  ["focusin", focus],
  ["focusout", blur],
  ["keydown", onKey],
]

function add(el, place) {
  if (!panes.size) for (const [name, run] of ON_PAGE) window.addEventListener(name, run, true)
  panes.set(el, place)
  el.addEventListener("wheel", onWheel, { capture: true, passive: false })
}

function remove(el) {
  panes.delete(el)
  el.removeEventListener("wheel", onWheel, { capture: true })
  for (const how of Object.keys(inside)) if (inside[how] === el) inside[how] = null
  if (!panes.size) for (const [name, run] of ON_PAGE) window.removeEventListener(name, run, true)
}

export const vTextPlace = {
  mounted: (el, { value }) => add(el, value),
  updated: (el, { value }) => panes.set(el, value),
  beforeUnmount: remove,
}
