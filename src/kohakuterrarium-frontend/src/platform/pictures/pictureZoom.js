/**
 * Looking at a picture: whole at first, larger by wheel, pinch, press or key, moved about by
 * dragging. Every place that shows one picture large does it with this.
 */

import { cssZoom } from "@/platform/textSize/cssZoom"

const STEP = 1.25
const MOST = 32
// Wider or higher than this no browser draws a picture as a whole.
const MOST_PX = 60_000
// So much larger than its own size, the points of a picture are what one looks for.
const POINTS_FROM = 3
const DRAG_PX = 4
const TAP_PX = 24
const TAP_MS = 320
const LINE_PX = 16
const ARROWS = { ArrowLeft: [-60, 0], ArrowRight: [60, 0], ArrowUp: [0, -60], ArrowDown: [0, 60] }

const between = (low, value, high) => Math.max(low, Math.min(high, value))
const share = (at, start, size) => (size ? between(0, (at - start) / size, 1) : 0.5)
const middle = ([a, b]) => ({ x: (a.clientX + b.clientX) / 2, y: (a.clientY + b.clientY) / 2 })
const apart = ([a, b]) => Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY) || 1

const DRAWING_PX = 640

/** The size at 100 % of what the `<img>` shows. A `drawing` has none to speak of and counts as large. */
export function ownSizeOf({ naturalWidth: width = 0, naturalHeight: height = 0 }, drawing = false) {
  if (!drawing || !width || width >= DRAWING_PX) return { width, height }
  return { width: DRAWING_PX, height: (height * DRAWING_PX) / width }
}

/**
 * Lets the user look into `picture`, an element in the scrolling `stage`.
 *
 * `ownSize()` gives the `{width, height}` of the picture at 100 %, zeros while unknown.
 * `onChange({percent, fits, isOriginal, larger})` tells how it is shown. With `isMarked()` a
 * drag, a click and a tap belong to somebody else; a picture without points of its own
 * (`hasPoints`) stays smooth at any size. `keys` is the element whose keys count,
 * the stage unless named: + and -, 0 for the whole picture, 1 for its own size, arrows.
 */
export function pictureZoom(
  stage,
  picture,
  { ownSize, onChange = () => {}, isMarked = () => false, hasPoints = () => true, keys = stage },
) {
  // The size on the screen by the picture's own; null: as large as fits.
  let scale = null
  let fitting = 1
  let measured = false
  // What the last zoom kept in its place: a small picture lies in the middle and can only be
  // brought to where one points once it is larger than the stage.
  let held = null

  function measure() {
    const own = ownSize()
    const style = getComputedStyle(stage)
    const pad = (...sides) =>
      sides.reduce((sum, side) => sum + (Number.parseFloat(style[`padding${side}`]) || 0), 0)
    const width = stage.offsetWidth - pad("Left", "Right")
    const height = stage.offsetHeight - pad("Top", "Bottom")
    measured = own.width > 0 && own.height > 0 && width > 0 && height > 0
    fitting = measured ? Math.min(1, width / own.width, height / own.height) : 1
    const room = measured ? Math.min(width / own.width, height / own.height) : 1
    const high = Math.max(2, Math.min(MOST, MOST_PX / Math.max(own.width, own.height, 1)))
    return { own, room, high }
  }

  function draw() {
    const { own, high } = measure()
    if (scale !== null) scale = Math.min(scale, high)
    if (scale !== null && scale <= fitting * 1.001) scale = null
    const shown = scale ?? fitting
    picture.style.width = measured ? `${Math.max(1, Math.floor(own.width * shown))}px` : ""
    picture.style.imageRendering = shown >= POINTS_FROM && hasPoints() ? "pixelated" : ""
    const larger = scale !== null
    stage.style.touchAction = larger ? "pan-x pan-y" : "pan-y"
    if (!isMarked()) stage.style.cursor = larger ? "grab" : ""
    onChange({
      percent: measured ? Math.max(1, Math.round(shown * 100)) : 0,
      fits: !larger,
      isOriginal: Math.abs(shown - 1) < 0.005,
      larger,
    })
  }

  /** Which part of the picture belongs to the place `at` on the screen. */
  function placeAt(at) {
    const isHeld =
      held &&
      Math.hypot(at.x - held.at.x, at.y - held.at.y) < 2 &&
      stage.scrollLeft === held.left &&
      stage.scrollTop === held.top
    if (isHeld) return held.place
    const box = picture.getBoundingClientRect()
    return { x: share(at.x, box.left, box.width), y: share(at.y, box.top, box.height) }
  }

  /** Show it `next` times its own size; what lies at `from` on the screen comes to `to`. */
  function zoomTo(next, from = null, to = from) {
    const box = stage.getBoundingClientRect()
    const at = from || { x: box.left + box.width / 2, y: box.top + box.height / 2 }
    const goal = to || at
    const { x, y } = placeAt(at)
    scale = next
    draw()
    const after = picture.getBoundingClientRect()
    const css = cssZoom(stage)
    stage.scrollLeft += (after.left + x * after.width - goal.x) / css
    stage.scrollTop += (after.top + y * after.height - goal.y) / css
    const { scrollLeft: left, scrollTop: top } = stage
    held = scale === null ? null : { at: goal, place: { x, y }, left, top }
  }

  function refresh() {
    held = null
    draw()
  }

  const now = () => scale ?? fitting
  const zoomBy = (factor, from, to) => measured && zoomTo(now() * factor, from, to)
  const fit = () => zoomTo(null)
  const original = (at) => measured && zoomTo(1, at)

  /** Whole, or large at the place `at`: its own size, or more where that is hardly larger. */
  function toggle(at) {
    if (scale !== null) return zoomTo(null)
    const { room } = measure()
    if (!measured) return
    zoomTo(fitting < 0.83 ? 1 : fitting * between(2, Math.floor(room), 8), at)
  }

  function onWheel(event) {
    if (event.shiftKey || !event.deltaY || Math.abs(event.deltaX) > Math.abs(event.deltaY)) return
    // Nothing is smaller than the whole picture: what lies around it may scroll.
    if (event.deltaY > 0 && scale === null && !event.ctrlKey) return
    event.preventDefault()
    const px = event.deltaY * (event.deltaMode ? LINE_PX : 1)
    // Two fingers on a touchpad come as small steps with Ctrl.
    const factor = Math.exp(-between(-240, px, 240) * (event.ctrlKey ? 0.01 : 0.002))
    zoomBy(factor, { x: event.clientX, y: event.clientY })
  }

  let drag = null
  let dragged = false
  let byFinger = false

  function onDown(event) {
    byFinger = event.pointerType === "touch"
    dragged = false
    if (byFinger || event.button || scale === null || isMarked()) return
    // A press on a scroll bar is not one on the picture.
    if (event.target === stage && event.offsetX > stage.clientWidth) return
    if (event.target === stage && event.offsetY > stage.clientHeight) return
    drag = { x: event.clientX, y: event.clientY, left: stage.scrollLeft, top: stage.scrollTop }
  }

  function onMove(event) {
    if (!drag) return
    const [x, y] = [event.clientX - drag.x, event.clientY - drag.y]
    if (!dragged && Math.hypot(x, y) < DRAG_PX) return
    if (!dragged) {
      dragged = true
      stage.setPointerCapture?.(event.pointerId)
      stage.style.cursor = "grabbing"
    }
    const css = cssZoom(stage)
    stage.scrollLeft = drag.left - x / css
    stage.scrollTop = drag.top - y / css
  }

  function onUp() {
    if (drag && dragged) stage.style.cursor = "grab"
    drag = null
  }

  function onClick(event) {
    // The end of a drag, wherever it was, chooses nothing.
    if (dragged) event.stopPropagation()
    const isOn = picture.contains(event.target)
    if (dragged || byFinger || !isOn || isMarked()) return void (dragged = false)
    toggle({ x: event.clientX, y: event.clientY })
  }

  let pinch = null
  let tap = null
  let last = null

  function onTouchStart(event) {
    const { touches } = event
    tap =
      touches.length === 1 ? { x: touches[0].clientX, y: touches[0].clientY, t: Date.now() } : null
    if (touches.length !== 2) return void (pinch = null)
    if (event.cancelable) event.preventDefault()
    last = null
    pinch = { apart: apart(touches), scale: now(), at: middle(touches) }
  }

  function onTouchMove(event) {
    const { touches } = event
    if (tap && Math.hypot(touches[0].clientX - tap.x, touches[0].clientY - tap.y) > TAP_PX / 2)
      tap = null
    if (!pinch || touches.length !== 2 || !measured) return
    if (event.cancelable) event.preventDefault()
    const at = middle(touches)
    zoomTo((pinch.scale * apart(touches)) / pinch.apart, pinch.at, at)
    pinch.at = at
  }

  function onTouchEnd(event) {
    if (event.touches.length) return
    pinch = null
    const done = tap && Date.now() - tap.t < TAP_MS ? tap : null
    tap = null
    if (!done || isMarked()) return void (last = null)
    const again = last && done.t - last.t < TAP_MS
    if (!again || Math.hypot(done.x - last.x, done.y - last.y) > TAP_PX) return void (last = done)
    last = null
    if (event.cancelable) event.preventDefault()
    toggle(done)
  }

  function onKey(event) {
    if (event.ctrlKey || event.metaKey || event.altKey || event.defaultPrevented) return
    if (event.target.closest?.("input, textarea, [contenteditable=true]")) return
    const { key } = event
    if (key in ARROWS && scale !== null) stage.scrollBy(...ARROWS[key])
    else if (key === "+" || key === "=") zoomBy(STEP)
    else if (key === "-" || key === "_") zoomBy(1 / STEP)
    else if (key === "0") fit()
    else if (key === "1") original()
    else return
    event.preventDefault()
    event.stopPropagation()
  }

  // Safari makes a pinch into a zoom of the page.
  const onGesture = (event) => event.preventDefault()
  const listeners = [
    [stage, "wheel", onWheel],
    [stage, "pointerdown", onDown],
    [stage, "pointermove", onMove],
    [stage, "pointerup", onUp],
    [stage, "pointercancel", onUp],
    [stage, "click", onClick],
    [stage, "touchstart", onTouchStart],
    [stage, "touchmove", onTouchMove],
    [stage, "touchend", onTouchEnd],
    [stage, "touchcancel", onTouchEnd],
    [stage, "gesturestart", onGesture],
    [keys, "keydown", onKey],
  ]
  for (const [on, name, run] of listeners) on.addEventListener(name, run, { passive: false })
  const resized = globalThis.ResizeObserver && new ResizeObserver(refresh)
  // Scroll bars that come and go are no other size of it.
  resized?.observe(stage, { box: "border-box" })
  draw()

  return {
    zoomBy,
    larger: () => zoomBy(STEP),
    smaller: () => zoomBy(1 / STEP),
    fit,
    original,
    /** Measure again, after another picture came or what `isMarked` says changed. */
    refresh,
    destroy() {
      for (const [on, name, run] of listeners) on.removeEventListener(name, run)
      resized?.disconnect()
    },
  }
}
