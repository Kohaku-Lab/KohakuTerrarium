/** Whether pictures of creatures and Gems are shown, whether they move, and how large they are in the chat. */

import { computed, ref } from "vue"

import { getHybridPrefSync, onPrefsReplaced, setHybridPref } from "@/platform/prefs/uiPrefs"

const SHOWN = "kt.looks"
const SIZE = "kt.looks.size"
/** The size of the figure on the composer of a phone, in px. */
export const PHONE_PX = 120
const PX = { small: 160, medium: 200, large: 240 }
export const CHAT_SIZES = Object.keys(PX)

const read = () => {
  const size = getHybridPrefSync(SIZE, "small")
  return {
    shown: getHybridPrefSync(SHOWN, "1") !== "0",
    size: CHAT_SIZES.includes(size) ? size : "small",
  }
}
const chosen = ref(read())
onPrefsReplaced(() => (chosen.value = read()))

const reduced = ref(false)
const asked =
  typeof matchMedia === "function" ? matchMedia("(prefers-reduced-motion: reduce)") : null
if (asked) {
  reduced.value = asked.matches
  asked.addEventListener?.("change", (event) => (reduced.value = event.matches))
}

/** The switch in Settings. */
export const looksShown = computed({
  get: () => chosen.value.shown,
  set(on) {
    chosen.value = { ...chosen.value, shown: on }
    setHybridPref(SHOWN, on ? "1" : "0")
  },
})
export const looksMove = computed(() => chosen.value.shown && !reduced.value)

/** One of `CHAT_SIZES`. */
export const chatSize = computed({
  get: () => chosen.value.size,
  set(size) {
    chosen.value = { ...chosen.value, size }
    setHybridPref(SIZE, size)
  },
})
/** The size of the figure on the composer of a wide page, in px. */
export const chatPx = computed(() => PX[chosen.value.size])
