import { onBeforeUnmount, readonly, ref, toValue, watch } from "vue"

// How long an answer has to lie where it is before it counts: longer than a double press
// takes, shorter than the time between two presses that are meant.
export const SETTLE_MS = 450
// What moves within this time of a turn of the wheel, a swipe or a key such as Tab was moved by
// the person.
const BY_HAND_MS = 200
// A push of less than the height of a key puts no other answer under the finger.
const NEAR_PX = 24

// How to hold the answers of each view that shows some: one that leaves uncovers others.
const holds = new Set()

/** Every element around `el`, itself included: one of them changes its size when `el` is pushed. */
function around(el) {
  const found = []
  for (let one = el; one && one !== document.documentElement; one = one.parentElement)
    found.push(one)
  return found
}

function placeOf(el) {
  const { x, y, width } = el.getBoundingClientRect()
  return [x, y, x + width]
}

/**
 * For a view with answers to a question: a press counts only for the question the person could
 * see. `guard(fn)` runs `fn` unless the answers in `el`, a ref, came or changed their place, or
 * others left, just before; the person's own scrolling does not count. `ready` tells whether it
 * would, so that they can look it. A change of `what()` counts as another question. A key that is
 * held down answers once.
 */
export function useSettledTap(el, what = () => "") {
  const ready = ref(false)
  let place = [0, 0, 0]
  let timer
  let handAt = 0

  function hold() {
    ready.value = false
    clearTimeout(timer)
    timer = setTimeout(() => (ready.value = true), SETTLE_MS)
  }

  /** Notice where the answers are now. */
  function look() {
    const now = placeOf(el.value)
    const byHand = Date.now() - handAt <= BY_HAND_MS
    if (!byHand && now.every((at, i) => Math.abs(at - place[i]) < NEAR_PX)) return
    place = now
    if (!byHand) hold()
  }

  // What slides in is followed until it lies still.
  function follow() {
    if (!el.value) return
    look()
    if (!ready.value) requestAnimationFrame(follow)
  }

  const moved = () => {
    const was = ready.value
    look()
    if (was && !ready.value) requestAnimationFrame(follow)
  }
  const noteHand = () => (handAt = Date.now())
  function scrolled() {
    // A swipe goes on by itself once the finger is lifted.
    if (Date.now() - handAt <= BY_HAND_MS) noteHand()
    moved()
  }
  const byKey = ({ key }) => !["Enter", " "].includes(key) && noteHand()
  const once = (event) => {
    if (event.key === "Enter" && event.repeat && event.target.closest("button"))
      event.preventDefault()
  }

  function start(shown, _, onCleanup) {
    if (!shown) return
    const listening = new AbortController()
    const passive = { capture: true, passive: true, signal: listening.signal }
    window.addEventListener("wheel", noteHand, passive)
    window.addEventListener("touchmove", noteHand, passive)
    window.addEventListener("keydown", byKey, passive)
    window.addEventListener("scroll", scrolled, passive)
    window.addEventListener("resize", moved, passive)
    shown.addEventListener("keydown", once, { capture: true, signal: listening.signal })
    const sizes = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(moved)
    for (const one of around(shown)) sizes?.observe(one)
    place = placeOf(shown)
    holds.add(hold)
    hold()
    follow()
    onCleanup(() => {
      listening.abort()
      sizes?.disconnect()
      clearTimeout(timer)
      holds.delete(hold)
      for (const other of holds) other()
    })
  }
  watch(el, start, { flush: "post", immediate: true })
  watch(() => toValue(what), hold)
  onBeforeUnmount(() => clearTimeout(timer))

  function guard(fn) {
    if (el.value) moved()
    if (ready.value) fn()
  }
  return { ready: readonly(ready), guard }
}
