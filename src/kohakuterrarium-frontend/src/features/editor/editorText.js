/** The options of a Monaco editor whose text is `size` times as large as usual; line numbers and the height of a line follow. */
export const editorText = (size) => ({ fontSize: Math.round(13.5 * size * 2) / 2 })

/** The font of an editor of `monaco`: its own, and for the signs of Chinese that of the page. */
export function editorFont(monaco) {
  const han = getComputedStyle(document.documentElement).getPropertyValue("--kt-font-han")
  if (!han) return {}
  const own = monaco.editor.EditorOptions.fontFamily.defaultValue.replace(/,\s*monospace$/, "")
  return { fontFamily: `${own}, ${han}, monospace` }
}
