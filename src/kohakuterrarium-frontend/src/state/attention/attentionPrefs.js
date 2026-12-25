import { reactive } from "vue"

import { inEditor } from "@/platform/desktop/vscode/editor"
import { ensureUIPrefsLoaded, getHybridPrefSync, setHybridPref } from "@/platform/prefs/uiPrefs"

export const ATTENTION_PREF_KEYS = {
  dynamicTitle: "kt.attention.dynamicTitle",
  completionBadge: "kt.attention.completionBadge",
  inputRequiredBadge: "kt.attention.inputRequiredBadge",
  systemNotifications: "kt.attention.systemNotifications",
  notifyWaiting: "kt.attention.notifyWaiting",
  notifyCompletion: "kt.attention.notifyCompletion",
  notificationPreview: "kt.attention.notificationPreview",
  attentionSound: "kt.attention.attentionSound",
  soundWaiting: "kt.attention.soundWaiting",
  soundCompletion: "kt.attention.soundCompletion",
  faviconBadge: "kt.attention.faviconBadge",
  desktopAttention: "kt.attention.desktopAttention",
}

export const attentionPrefDefaults = {
  dynamicTitle: true,
  completionBadge: true,
  inputRequiredBadge: true,
  systemNotifications: false,
  notifyWaiting: true,
  notifyCompletion: false,
  notificationPreview: true,
  attentionSound: false,
  soundWaiting: true,
  soundCompletion: false,
  faviconBadge: true,
  desktopAttention: true,
}

// Messages of VS Code ask for no permission, so they have a switch of their own that is on.
const EDITOR_NOTIFICATIONS = "kt.attention.editorNotifications"

const isEditors = (name) => name === "systemNotifications" && inEditor()
const keyOf = (name) => (isEditors(name) ? EDITOR_NOTIFICATIONS : ATTENTION_PREF_KEYS[name])
const defaultOf = (name) => isEditors(name) || attentionPrefDefaults[name]

const state = reactive({ ...attentionPrefDefaults })

/** Read the choices again from where this browser keeps them. */
export function hydrateAttentionPrefs() {
  for (const name of Object.keys(ATTENTION_PREF_KEYS)) {
    state[name] = !!getHybridPrefSync(keyOf(name), defaultOf(name), { json: true })
  }
}

export function initializeAttentionPrefs() {
  hydrateAttentionPrefs()
  void ensureUIPrefsLoaded().then(hydrateAttentionPrefs)
}

export function useAttentionPrefs() {
  function set(name, value) {
    if (!(name in ATTENTION_PREF_KEYS)) return
    state[name] = !!value
    setHybridPref(keyOf(name), state[name], { json: true })
  }

  return { state, set }
}
