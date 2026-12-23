/** How often each command and skill was used from this browser: `{ "command:goal": 3 }`. */

import { ref } from "vue"

import { readLocalJsonPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const KEY = "kt.v2.slash.used"

const used = ref(null)

export function useCommandUse() {
  used.value = readLocalJsonPref(KEY, {}) || {}
  function note(key) {
    used.value = { ...used.value, [key]: (used.value[key] || 0) + 1 }
    writeLocalPref(KEY, JSON.stringify(used.value))
  }
  return { used, note }
}
