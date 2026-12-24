/** Inside VS Code: says when the KT shown is the one of the desktop app, and when that is gone. */

import { computed, ref } from "vue"

import { editorApp, inEditor, onEditor } from "@/platform/desktop/vscode/editor"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const KNOWN = "kt.vscode.app.known"

const state = ref("")
// The user closed the line about the app that runs, for good.
const known = ref(false)
// They closed the one about the app that is gone; it comes again the next time.
const ignored = ref(false)

/** "runs" or "gone" for the line to show, or "". */
export const appNotice = computed(() => {
  if (state.value === "gone") return ignored.value ? "" : "gone"
  return known.value ? "" : state.value
})

export function dismissApp() {
  if (state.value === "gone") return (ignored.value = true)
  known.value = true
  writeLocalPref(KNOWN, "1")
}

/** Start watching; returns the function that stops. */
export function watchApp() {
  if (!inEditor()) return () => {}
  const look = () => {
    state.value = editorApp()
    if (state.value !== "gone") ignored.value = false
  }
  known.value = readLocalPref(KNOWN) !== null
  look()
  const stop = onEditor("server", look)
  return () => {
    stop()
    state.value = ""
  }
}
