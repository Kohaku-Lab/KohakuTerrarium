/** What VS Code said that every session of the page may take up: the open file, and what was asked there. */

import { shallowRef } from "vue"

import { inEditor, onEditor, tellEditor } from "@/platform/desktop/vscode/editor"

/** `{path, lines, text, unsaved}` of the file open in VS Code, or null. */
export const editorFile = shallowRef(null)

/** `{file, say}` that was asked in VS Code and no session has taken yet, or null. */
export const editorAsk = shallowRef(null)

/** Start listening, and say so; returns the function that stops. */
export function listenToEditor() {
  if (!inEditor()) return () => {}
  const used = () => tellEditor("used")
  const stops = [
    onEditor("open-file", ({ file }) => (editorFile.value = file)),
    onEditor("ask", ({ file, say }) => (editorAsk.value = { file, say })),
    () => window.removeEventListener("focus", used),
  ]
  window.addEventListener("focus", used)
  tellEditor("listens")
  return () => stops.forEach((stop) => stop())
}
