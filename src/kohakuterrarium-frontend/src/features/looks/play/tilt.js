/** How far the phone is tipped to a side, for the figure on it: only in the app of a phone. */

import { onBeforeUnmount, ref, watch } from "vue"

import { looksMove } from "@/features/looks/store/shown"
import { appHands } from "@/platform/device/phoneApp"
import { hand, onHand } from "@/platform/device/phoneHands"

// She leans half as far as the phone, and never lies down.
const SHARE = 0.5
const MOST_DEGREES = 14
// A phone on the table says nothing of a side.
const FLAT = 2

let users = 0

/** The degrees by which gravity pulls to the right of the screen, from what the phone feels along its edges. */
export function leanOf({ x, y }) {
  if (Math.hypot(x, y) < FLAT) return 0
  const degrees = (Math.atan2(-x, Math.abs(y)) * 180) / Math.PI
  return Math.round(Math.max(-MOST_DEGREES, Math.min(MOST_DEGREES, degrees * SHARE))) || 0
}

/** The degrees for a figure while `shows()`; 0 where nothing is felt. */
export function useTilt(shows) {
  const degrees = ref(0)
  if (!appHands()) return degrees
  let stop = null
  const listen = (on) => {
    if (on === !!stop) return
    if (on) stop = onHand("tilt", (felt) => (degrees.value = leanOf(felt)))
    else {
      stop()
      stop = null
      degrees.value = 0
    }
    users += on ? 1 : -1
    if (users === (on ? 1 : 0)) hand("tilt", { on })
  }
  watch(() => looksMove.value && shows(), listen, { immediate: true })
  onBeforeUnmount(() => listen(false))
  return degrees
}
