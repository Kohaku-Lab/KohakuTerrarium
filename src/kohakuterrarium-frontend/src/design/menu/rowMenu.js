/**
 * A right click on a row that has a "⋯": its menu opens where the pointer is. The row has
 * `@contextmenu="openRowMenu"`, and its button `data-row-more`.
 */

const OWN_MENU =
  "a[href], input, textarea, select, [contenteditable]:not([contenteditable='false'])"

const selected = () => window.getSelection()?.toString() || ""
// Some systems select the word under the pointer with a right click itself.
let selectedBefore = ""
window.addEventListener("pointerdown", () => (selectedBefore = selected()), true)

/** Whether the browser's own menu is the useful one: on a link, in a field, for text that was selected. */
export function keepsBrowserMenu(event) {
  return !!event.target.closest?.(OWN_MENU) || !!(selectedBefore && selected())
}

export function openRowMenu(event) {
  if (event.defaultPrevented || keepsBrowserMenu(event)) return
  const more = event.currentTarget.querySelector("[data-row-more]")
  if (!more || more.disabled) return
  event.preventDefault()
  const { clientX: x, clientY: y } = event
  // A key opens it where the button is.
  if (x || y) standAt(more, new DOMRect(x, y, 1, 1))
  // As a press does: the keys go to the menu from there.
  more.focus({ preventScroll: true })
  more.click()
}

/** Have `button` say `place` is its own until the next key or press, for the menu that is put beside it. */
function standAt(button, place) {
  button.getBoundingClientRect = () => place
  const ends = new AbortController()
  const end = () => {
    delete button.getBoundingClientRect
    ends.abort()
  }
  for (const type of ["pointerdown", "keydown"])
    window.addEventListener(type, end, { capture: true, signal: ends.signal })
}
