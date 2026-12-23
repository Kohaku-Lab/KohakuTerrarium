import EditorWorker from "monaco-editor/esm/vs/editor/editor.worker?worker"

/** The parts of each language that need no worker of their own: the colours. */
const COLOURS_ONLY = { tokens: true }

let loading = null

/**
 * The code editor, loaded when it is first needed. Its worker finds changes, links
 * and words; the language services for JSON, CSS, HTML and TypeScript are off.
 */
export function loadMonaco() {
  if (!loading) {
    globalThis.MonacoEnvironment = { getWorker: () => new EditorWorker() }
    loading = import("monaco-editor").then((monaco) => {
      const { json, css, html, typescript } = monaco.languages || {}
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
    })
    // A failed download is tried again the next time.
    loading.catch(() => (loading = null))
  }
  return loading
}
