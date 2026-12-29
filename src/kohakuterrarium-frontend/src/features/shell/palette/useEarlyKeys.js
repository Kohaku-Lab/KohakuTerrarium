import { onScopeDispose, watch } from "vue"

// A field that is not there by then, as without a line to the server, holds no keys back.
const LONGEST_MS = 10_000

/**
 * Give the search what is typed between its opening and the moment its field has the focus,
 * in place of whatever has the focus until then. Returns what to call at that moment.
 *
 * @param {ReturnType<import("@/state/palette/palette").usePaletteStore>} palette
 */
export function useEarlyKeys(palette) {
  let timer = null

  function take(event) {
    const { key } = event
    const isText = key.length === 1
    // With AltGr a key writes a sign and counts as Ctrl and Alt too.
    const isShortcut = event.ctrlKey || event.metaKey || event.altKey
    if (event.isComposing || (isShortcut && !(isText && event.getModifierState("AltGraph")))) return
    if (isText) palette.query += key
    else if (key === "Backspace") palette.query = palette.query.slice(0, -1)
    else if (key === "Escape") palette.closePalette()
    else if (!["Enter", "Tab"].includes(key)) return
    event.preventDefault()
    event.stopImmediatePropagation()
  }

  function stop() {
    clearTimeout(timer)
    window.removeEventListener("keydown", take, true)
  }

  function begin() {
    stop()
    window.addEventListener("keydown", take, true)
    timer = setTimeout(stop, LONGEST_MS)
  }

  watch(
    () => palette.open,
    (open) => (open ? begin() : stop()),
    { immediate: true, flush: "sync" },
  )
  onScopeDispose(stop)
  return stop
}
