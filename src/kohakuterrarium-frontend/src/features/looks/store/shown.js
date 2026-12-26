/** Which pictures of creatures and Gems are shown, whether they move, and how large the figure in the chat is. */

import { computed, ref } from "vue"

import { getHybridPrefSync, onPrefsReplaced, setHybridPref } from "@/platform/prefs/uiPrefs"

const SHOWN = "kt.looks"
const FACES = "kt.looks.faces"
const SIZE = "kt.looks.size"
const MOVES = "kt.looks.moves"
const PLACE = "kt.looks.place"
/** The size of the figure on the composer of a phone, in px. */
export const PHONE_PX = 120
const PX = { none: 0, small: 160, medium: 200, large: 240 }
export const CHAT_SIZES = Object.keys(PX)

const read = () => {
  const size = getHybridPrefSync(SIZE, "small")
  return {
    shown: getHybridPrefSync(SHOWN, "1") !== "0",
    faces: getHybridPrefSync(FACES, "1") !== "0",
    size: CHAT_SIZES.includes(size) ? size : "small",
    // Null as long as nothing was chosen.
    moves: { 1: true, 0: false }[getHybridPrefSync(MOVES, null)] ?? null,
  }
}
const chosen = ref(read())

const reduced = ref(false)
const asked =
  typeof matchMedia === "function" ? matchMedia("(prefers-reduced-motion: reduce)") : null
if (asked) {
  reduced.value = asked.matches
  asked.addEventListener?.("change", (event) => (reduced.value = event.matches))
}

/** The switch for all of them. */
export const looksShown = computed({
  get: () => chosen.value.shown,
  set(on) {
    chosen.value = { ...chosen.value, shown: on }
    setHybridPref(SHOWN, on ? "1" : "0")
  },
})
/** Whether lists, tabs and messages show faces and small animals; set by a switch of its own. */
export const facesShown = computed({
  get: () => chosen.value.shown && chosen.value.faces,
  set(on) {
    chosen.value = { ...chosen.value, faces: on }
    setHybridPref(FACES, on ? "1" : "0")
  },
})
/** Whether they are animated, else each shows a still picture of what happens; as the system asks until the user has chosen. */
export const looksAnimated = computed({
  get: () => chosen.value.moves ?? !reduced.value,
  set(on) {
    chosen.value = { ...chosen.value, moves: on }
    setHybridPref(MOVES, on ? "1" : "0")
  },
})
export const looksMove = computed(() => chosen.value.shown && looksAnimated.value)

/** The figure on the message box: one of `CHAT_SIZES`, `none` for no figure there. */
export const chatSize = computed({
  get: () => chosen.value.size,
  set(size) {
    chosen.value = { ...chosen.value, size }
    setHybridPref(SIZE, size)
  },
})
const readPlace = () => {
  const kept = getHybridPrefSync(PLACE, null, { json: true })
  return Number.isFinite(kept) ? Math.max(0, Math.min(1, kept)) : null
}
const place = ref(readPlace())
onPrefsReplaced(() => {
  chosen.value = read()
  place.value = readPlace()
})
if (typeof window !== "undefined")
  window.addEventListener("storage", ({ key }) => {
    if (key === PLACE || key === null) place.value = readPlace()
  })
/** Where the user has put it on this device, from 0 at the left end of the chat to 1 at the right one; null for its own place. */
export const chatPlace = computed({
  get: () => place.value,
  set(at) {
    place.value = at
    setHybridPref(PLACE, at, { json: true })
  },
})
/** Its size on a wide page in px, 0 for none on any page. */
export const chatPx = computed(() => PX[chosen.value.size])
