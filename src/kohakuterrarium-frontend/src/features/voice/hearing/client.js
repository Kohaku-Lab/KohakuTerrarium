/**
 * The model in this browser that hears: chosen for this host and account alone, never
 * kept on the server. Null while the model of KT hears.
 */

import { computed, ref } from "vue"

import { accountKey } from "@/platform/hosts/accountKey"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const KEY = "kt.voice.client"
const version = ref(0)

/** The recognizer chosen in this browser: `{ selector, label }`, or null for the model of KT. */
export function currentClient() {
  try {
    const kept = JSON.parse(readLocalPref(accountKey(KEY)) || "null")
    if (kept && typeof kept.selector === "string" && kept.selector)
      return {
        selector: kept.selector,
        label: typeof kept.label === "string" && kept.label ? kept.label : kept.selector,
      }
  } catch {
    /* a broken value means none */
  }
  return null
}

/** The same, for what the page shows; follows the host, the account and another tab. */
export const clientChosen = computed(() => {
  version.value
  return currentClient()
})

/** Choose the recognizer of `selector`, shown as `label`, for this browser. */
export function chooseClient({ selector, label }) {
  if (!selector) return
  return save(JSON.stringify({ selector, label: label || selector }))
}

/** Give the speaking back to the model of KT. */
export function clearClient() {
  return save(null)
}

function save(value) {
  const saved = writeLocalPref(accountKey(KEY), value)
  version.value++
  return saved
}

if (typeof window !== "undefined")
  window.addEventListener("storage", (event) => {
    if (event.key == null || event.key.startsWith(KEY)) version.value++
  })
