/**
 * Call `focus` once more when the page gets the focus of VS Code and nothing in it has it.
 * VS Code focuses the page after a command, and a field focused just before loses it by that.
 * A press or a key of the user in between ends the wait.
 */
export function focusAgain(focus) {
  const wait = new AbortController()
  const { signal } = wait
  const end = () => wait.abort()
  const again = () => {
    end()
    if (document.activeElement === document.body) focus()
  }
  // Without capture: only the window's own focus is heard, not that of a field.
  window.addEventListener("focus", again, { signal })
  window.addEventListener("pointerdown", end, { capture: true, signal })
  window.addEventListener("keydown", end, { capture: true, signal })
}
