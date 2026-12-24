/** The text size of each place of `places.js`, kept on this device. */

import { reactive } from "vue"

import { useDensity } from "@/platform/device/useDensity"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"
import { TEXT_PLACES } from "@/platform/textSize/places"

const KEY = "kt.textSizes"
const STEP = 0.1

const chosen = reactive({})
const { isCompact } = useDensity()

const rounded = (value) => Math.round(value * 100) / 100

function within(place, value) {
  const { min, max } = TEXT_PLACES[place]
  return rounded(Math.max(min, Math.min(max, value)))
}

function readAgain() {
  const kept = readLocalJsonPref(KEY, null) || {}
  for (const place of Object.keys(TEXT_PLACES)) {
    if (Number.isFinite(kept[place])) chosen[place] = within(place, kept[place])
    else delete chosen[place]
  }
}
readAgain()

if (typeof window !== "undefined") {
  // Another window of this browser changed a size, or cleared everything.
  window.addEventListener("storage", ({ key }) => (key === KEY || key === null) && readAgain())
}

function usualSize(place) {
  const { usual, phone = usual } = TEXT_PLACES[place]
  return isCompact.value ? phone : usual
}

/** The factor by which `place` is larger than the page around it. */
export const textSize = (place) => chosen[place] ?? usualSize(place)

/** The style that draws an element of `place` at its size, with all that is in it. */
export const textZoom = (place) => (textSize(place) === 1 ? null : { zoom: textSize(place) })

export const isUsualSize = (place) => textSize(place) === usualSize(place)

/** Whether `place` can still get larger (`by` = 1) or smaller (`by` = -1). */
export const canResize = (place, by) =>
  within(place, textSize(place) + by * STEP) !== textSize(place)

/** Make `place` `by` steps larger, or smaller for a negative number. */
export function resizeText(place, by) {
  chosen[place] = within(place, textSize(place) + by * STEP)
  keep()
}

/** Give `place` its usual size again. */
export function resetTextSize(place) {
  delete chosen[place]
  keep()
}

function keep() {
  writeLocalJsonPref(KEY, Object.keys(chosen).length ? { ...chosen } : null)
}
