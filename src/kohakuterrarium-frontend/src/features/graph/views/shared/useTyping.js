/**
 * Writing on the canvas with an on-screen keyboard: when it takes a part of
 * the canvas, the field with the focus is moved into what is left; when it
 * goes, the canvas is where it was, unless somebody moved it meanwhile.
 *
 * `size` is the ref of the canvas size, `open` the one of the keyboard.
 */

import { watch } from "vue"

import { moveFor } from "@/platform/device/motion"
import { ownRect } from "@/platform/device/pageZoom"

const PAD = 12

/**
 * How far to move the stretch `around` ([start, end]) so that it lies in
 * `room`; when it is too long, its end, but never without the start of `field`.
 */
export function shiftInto(around, field, room) {
  let by = 0
  if (around[1] > room[1]) by = room[1] - around[1]
  else if (around[0] < room[0]) by = Math.min(room[0] - around[0], room[1] - around[1])
  return Math.max(by, room[0] - field[0])
}

const HOLDS_FIELD = ".vue-flow__node, .kt-graph-card"

export function useTyping({ el, size, open, getViewport, setViewport }) {
  let before = null
  let moved = null

  function show() {
    const field = document.activeElement
    if (!el.value?.contains(field) || field === el.value) return
    const [canvas, around, own] = [el.value, field.closest(HOLDS_FIELD) || field, field].map((e) =>
      ownRect(e.getBoundingClientRect()),
    )
    const x = shiftInto(
      [around.left, around.right],
      [own.left, own.right],
      [canvas.left + PAD, canvas.right - PAD],
    )
    const y = shiftInto(
      [around.top, around.bottom],
      [own.top, own.bottom],
      [canvas.top + PAD, canvas.bottom - PAD],
    )
    if (!x && !y) return
    const now = getViewport()
    before ||= now
    moved = { x: now.x + x, y: now.y + y, zoom: now.zoom }
    setViewport(moved)
  }

  function goBack() {
    const now = getViewport()
    const still = moved && ["x", "y", "zoom"].every((k) => Math.abs(now[k] - moved[k]) < 0.5)
    if (still) setViewport(before, { duration: moveFor(200) })
    before = moved = null
  }

  watch([open, size], ([up]) => (up ? show() : goBack()), { flush: "post" })
}
