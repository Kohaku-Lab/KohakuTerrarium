/** Inside VS Code: says when the KT shown runs on another computer than the files VS Code has open. */

import { computed, ref } from "vue"

import {
  editorHere,
  editorServer,
  inEditor,
  onEditor,
  tellEditor,
} from "@/platform/desktop/vscode/editor"

const server = ref("")
const dismissed = ref("")

/** Whether to say so now. */
export const awayNotice = computed(() => server.value !== "" && server.value !== dismissed.value)

export function dismissAway() {
  dismissed.value = server.value
}

/** Have a KT started where VS Code has its files, and show that one. */
export const startBeside = () => tellEditor("start")

/** Start watching; returns the function that stops. */
export function watchAway() {
  if (!inEditor()) return () => {}
  const look = () => (server.value = editorHere() ? "" : editorServer())
  look()
  const stop = onEditor("server", look)
  return () => {
    stop()
    server.value = ""
  }
}
