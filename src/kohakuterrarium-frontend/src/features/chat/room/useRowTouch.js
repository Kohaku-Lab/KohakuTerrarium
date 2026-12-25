/** The two gestures of a message on a touch screen: hold for its actions, pull left to answer it. */

import { onBeforeUnmount, ref } from "vue"

const HOLD_MS = 480
const CLICK_AFTER_MS = 100
const MOVED_PX = 8
const PULL_FROM_PX = 12
const PULL_ENOUGH_PX = 50
const PULL_MOST_PX = 76
// Parts of a message that take a press or a sideways move themselves.
const OWN = "input, textarea, select, video, [contenteditable], .kt-inline-ui"

/** Whether something between `el` and `root` scrolls sideways. */
function scrollsSideways(el, root) {
  for (let at = el; at && at !== root; at = at.parentElement) {
    if (at.scrollWidth > at.clientWidth + 2) {
      const { overflowX } = getComputedStyle(at)
      if (overflowX === "auto" || overflowX === "scroll") return true
    }
  }
  return false
}

/** Drop the click that comes of lifting this finger, wherever it lands: a sheet may lie there by now. */
function swallowClick() {
  const stop = (event) => {
    event.preventDefault()
    event.stopPropagation()
    done()
  }
  const lifted = () => setTimeout(done, CLICK_AFTER_MS)
  const ways = { click: stop, pointerdown: done, pointerup: lifted, pointercancel: lifted }
  function done() {
    for (const [name, way] of Object.entries(ways)) window.removeEventListener(name, way, true)
  }
  for (const [name, way] of Object.entries(ways)) window.addEventListener(name, way, true)
}

export function useRowTouch({ enabled, onHold, onPull }) {
  /** How far the message is pulled, in px (0 or negative). */
  const pull = ref(0)
  let press = null

  function release() {
    clearTimeout(press?.timer)
    press = null
    pull.value = 0
  }

  const handlers = {
    onPointerdown(event) {
      if (!enabled() || event.button || !event.isPrimary || event.target.closest(OWN)) return
      const row = event.currentTarget
      press = {
        x: event.clientX,
        y: event.clientY,
        free: !scrollsSideways(event.target, row),
        pulling: false,
        timer: setTimeout(() => {
          release()
          swallowClick()
          onHold()
        }, HOLD_MS),
      }
    },
    onPointermove(event) {
      if (!press) return
      const dx = event.clientX - press.x
      const dy = event.clientY - press.y
      if (Math.hypot(dx, dy) > MOVED_PX) clearTimeout(press.timer)
      if (!press.pulling) {
        if (Math.abs(dy) > MOVED_PX + 2) return release()
        if (dx > -PULL_FROM_PX || !press.free) return
        press.pulling = true
        swallowClick()
      }
      pull.value = Math.max(-PULL_MOST_PX, Math.min(0, dx))
    },
    onPointerup() {
      if (!press) return
      const enough = pull.value < -PULL_ENOUGH_PX
      release()
      if (enough) onPull()
    },
    onPointercancel: release,
    // The browser's own menu of a long press would lie over the sheet.
    onContextmenu(event) {
      if (enabled() && !event.target.closest(OWN)) event.preventDefault()
    },
  }
  onBeforeUnmount(release)
  return { pull, handlers, enough: () => pull.value < -PULL_ENOUGH_PX }
}
