/**
 * useSendKey: which key sends, in every box where one writes to a creature.
 *
 * The user may choose what Enter alone does, for this device only (`kt.enter`).
 */

import { computed, ref } from "vue"

import { getHybridPrefSync, onPrefsReplaced, setHybridPref } from "../../prefs/uiPrefs.js"
import { isRealKey } from "./realKeyboard.js"
import { ENTER_CHOICES, sendsByKey } from "./rule.js"

const KEPT = "kt.enter"

const choice = ref("auto")
// What the key of a keyboard on the screen shows; undefined leaves it to the system.
const screenKey = computed(() => (choice.value === "send" ? "send" : undefined))
let initialized = false

function read() {
  const kept = getHybridPrefSync(KEPT)
  choice.value = ENTER_CHOICES.includes(kept) ? kept : "auto"
}

function initialize() {
  if (initialized || typeof window === "undefined") return
  initialized = true
  read()
  onPrefsReplaced(read)
  window.addEventListener("storage", (event) => event.key === KEPT && read())
}

function setChoice(value) {
  if (!ENTER_CHOICES.includes(value)) return
  initialize()
  choice.value = value
  setHybridPref(KEPT, value === "auto" ? null : value)
}

/** Whether this key press sends; `enter` instead of what was chosen on this device. */
export function isSendKey(event, enter = null) {
  initialize()
  return sendsByKey(event, { enter: enter ?? choice.value, real: isRealKey(event) })
}

export function useSendKey() {
  initialize()
  return { choice, setChoice, screenKey, isSendKey }
}

export function _resetSendKeyForTests() {
  initialized = false
  choice.value = "auto"
}
