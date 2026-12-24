/**
 * One press of Enter acts on one control. Where its keydown moved the focus, to a button or
 * a text field, the rest of the press does not act there as well.
 */
export function installOnePress(root = window) {
  let pressed = null
  const onKeydown = (event) => (pressed = event.target)
  const onKeypress = (event) => {
    if (event.key === "Enter" && pressed && event.target !== pressed) event.preventDefault()
  }
  root.addEventListener("keydown", onKeydown, true)
  root.addEventListener("keypress", onKeypress, true)
  return () => {
    root.removeEventListener("keydown", onKeydown, true)
    root.removeEventListener("keypress", onKeypress, true)
  }
}
