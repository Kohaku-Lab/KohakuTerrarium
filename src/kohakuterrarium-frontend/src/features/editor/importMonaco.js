import EditorWorker from "monaco-editor/esm/vs/editor/editor.worker?worker"

import { useLocaleStore } from "@/platform/i18n/locale"

/** The editor's own words: a file leaves them where the editor looks while it loads. */
const WORDS = {
  "zh-TW": () => import("monaco-editor/esm/nls.messages.zh-tw.js"),
  "zh-CN": () => import("monaco-editor/esm/nls.messages.zh-cn.js"),
  ja: () => import("monaco-editor/esm/nls.messages.ja.js"),
  de: () => import("monaco-editor/esm/nls.messages.de.js"),
  ko: () => import("monaco-editor/esm/nls.messages.ko.js"),
}

/** The parts of each language that need no worker of their own: the colours. */
const COLOURS_ONLY = { tokens: true }

/** An editor that closes calls off the work it still has; that is no error of the page. */
function hushCalledOff(event) {
  const { name, message } = event.reason ?? {}
  if (name === "Canceled" && message === "Canceled") event.preventDefault()
}

/**
 * Monaco with its worker, which finds changes, links and words. The language
 * services for JSON, CSS, HTML and TypeScript are off. It speaks the language the
 * page has now, for as long as the page is open; English when the words do not load.
 */
export async function importMonaco() {
  globalThis.MonacoEnvironment = { getWorker: () => new EditorWorker() }
  window.addEventListener("unhandledrejection", hushCalledOff)
  await WORDS[useLocaleStore().locale]?.().catch(() => {})
  const monaco = await import("monaco-editor")
  const { json, css, html, typescript } = monaco.languages
  for (const service of [
    json?.jsonDefaults,
    css?.cssDefaults,
    css?.scssDefaults,
    css?.lessDefaults,
    html?.htmlDefaults,
    html?.handlebarDefaults,
    html?.razorDefaults,
    typescript?.typescriptDefaults,
    typescript?.javascriptDefaults,
  ])
    service?.setModeConfiguration(COLOURS_ONLY)
  return monaco
}
