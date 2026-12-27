/** Where the face of a creature stands in a channel on a phone or tablet, chosen for this device. */

import { computed, ref } from "vue"

import { getHybridPrefSync, onPrefsReplaced, setHybridPref } from "@/platform/prefs/uiPrefs"

const KEPT = "kt.room.faces"
/** `beside` the name, with the text over the whole width, or in a `column` left of all that was said. */
export const FACE_PLACES = ["beside", "column"]

const read = () => (getHybridPrefSync(KEPT) === "column" ? "column" : "beside")
const chosen = ref(read())
const readAgain = () => (chosen.value = read())

onPrefsReplaced(readAgain)
if (typeof window !== "undefined")
  window.addEventListener("storage", ({ key }) => (key === KEPT || key === null) && readAgain())

export const facePlace = computed({
  get: () => chosen.value,
  set(place) {
    chosen.value = place
    setHybridPref(KEPT, place)
  },
})
