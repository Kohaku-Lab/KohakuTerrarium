/**
 * Keys that belong to an input method: the Enter that takes a Chinese word, the arrows that
 * choose one. The page never hears of them, so no field sends, picks or closes by such a key.
 */

/** Editors that follow the input method by themselves. */
const OWN_INPUT = ".monaco-editor, .xterm"

/** Safari ends a composition before the key that ended it, and marks that key only by 229. */
const isInputMethodKey = (event) => event.isComposing || event.keyCode === 229

/** Keep those keys from every handler of the page. Returns the function that ends it. */
export function installInputMethodGuard(root = window) {
  const onKeydown = (event) => {
    if (!isInputMethodKey(event) || event.target?.closest?.(OWN_INPUT)) return
    event.stopImmediatePropagation()
  }
  root.addEventListener("keydown", onKeydown, true)
  return () => root.removeEventListener("keydown", onKeydown, true)
}
