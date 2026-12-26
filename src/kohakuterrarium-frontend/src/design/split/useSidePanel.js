/**
 * A side panel that is open or folded to its strip. The user's choice is
 * remembered under `key`. Where the page around it is narrower than `room`
 * (rem) it folds by itself; opened there it floats over the page until it is
 * folded or the room is back, and the remembered choice stays as it was.
 */

import { computed, ref, watch } from "vue"

import { useNarrow } from "@/design/split/useNarrow"
import { getHybridPrefSync, setHybridPref } from "@/platform/prefs/uiPrefs"

export function useSidePanel({ key, panel, room }) {
  const chosen = ref(getHybridPrefSync(key) === "1")
  const narrow = useNarrow(() => panel.value?.parentElement, room)
  const floating = ref(false)
  watch(narrow, () => (floating.value = false))

  return {
    collapsed: computed(() => (narrow.value ? !floating.value : chosen.value)),
    floating,
    fold: () => (floating.value = false),
    toggle() {
      if (narrow.value) {
        floating.value = !floating.value
        return
      }
      chosen.value = !chosen.value
      setHybridPref(key, chosen.value ? "1" : "0")
    },
  }
}
