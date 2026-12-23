import EditorWorker from "monaco-editor/esm/vs/editor/editor.worker?worker"

/** The parts of each language that need no worker of their own: the colours. */
const COLOURS_ONLY = { tokens: true }

/**
 * Monaco with its worker, which finds changes, links and words. The language
 * services for JSON, CSS, HTML and TypeScript are off.
 */
export async function importMonaco() {
  globalThis.MonacoEnvironment = { getWorker: () => new EditorWorker() }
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
