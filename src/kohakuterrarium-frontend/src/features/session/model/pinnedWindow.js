/** The dock window that stands beside the text for good: its widget id, or "". Kept on this device, for every session. */

import { computed, ref } from "vue"

import { dockPanelComponent } from "@/ext/kinds/panels/dockPanels"
import { WIDGETS } from "@/features/session/model/registry"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const KEY = "kt.v2.window.pinned"
const pinned = ref(readLocalPref(KEY) || "")

/** The pinned window as a side view, or null; one whose extension is not there does not show. */
export const pinnedSide = computed(() => {
  const id = pinned.value
  return id && (WIDGETS[id] || dockPanelComponent(id)) ? { kind: "widget", payload: { id } } : null
})

export function setPinnedWindow(id) {
  pinned.value = id
  writeLocalPref(KEY, id || null)
}
