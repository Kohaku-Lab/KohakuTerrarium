/** What Enter alone does in a box one writes messages in, as chosen on this device. */
export const ENTER_CHOICES = ["auto", "send", "line"]

/**
 * Whether a key sends what is written. Ctrl or Cmd with Enter always does, Shift+Enter begins a
 * line. Enter alone does what was chosen; `auto` sends from a `real` keyboard only.
 */
export function sendsByKey(event, { enter = "auto", real = true } = {}) {
  if (event.isComposing || event.keyCode === 229 || event.key !== "Enter") return false
  if (event.shiftKey || event.altKey) return false
  if (event.ctrlKey || event.metaKey) return true
  return enter === "send" || (enter === "auto" && real)
}
