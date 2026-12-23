/** Whether messages say which file is open beside the chat; the switch in Settings. */

import { computed, ref } from "vue"

import { getHybridPrefSync, setHybridPref } from "@/platform/prefs/uiPrefs"

const PREF = "kt.workspace.tellOpenFile"
const kept = () => getHybridPrefSync(PREF, "1") !== "0"
const chosen = ref(null)

export const tellsOpenFile = computed({
  get: () => chosen.value ?? kept(),
  set(on) {
    chosen.value = on
    setHybridPref(PREF, on ? "1" : "0")
  },
})

/** Show in the switch what was set for every page of the user. */
export const readTellsOpenFile = () => (chosen.value = kept())
