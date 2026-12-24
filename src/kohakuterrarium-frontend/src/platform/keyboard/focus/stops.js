/** Where the keyboard can stand: the controls of a part of the page, and whether the user is at the keys now. */

const STOPS =
  'a[href], button, input, select, textarea, summary, iframe, [tabindex], [contenteditable="true"]'

const TEXT_FIELD =
  'textarea, [contenteditable="true"], input:not([type="button"], [type="checkbox"], [type="radio"], [type="range"], [type="submit"])'

export const isShown = (el) =>
  el.isConnected && (el.checkVisibility?.({ visibilityProperty: true }) ?? true)

export const isTextField = (el) => Boolean(el?.matches?.(TEXT_FIELD))

/** Of radio buttons in one group only the chosen one is a stop. */
function isOtherRadio(el, all) {
  if (el.type !== "radio" || !el.name || el.checked) return false
  return all.some((one) => one.type === "radio" && one.name === el.name && one.checked)
}

/** The elements of `root` that Tab goes through, in their order. */
export function tabStops(root) {
  const all = [...root.querySelectorAll(STOPS)]
  return all.filter(
    (el) => el.tabIndex >= 0 && !el.disabled && !isOtherRadio(el, all) && isShown(el),
  )
}

let key = ""
if (typeof window !== "undefined") {
  const heard = { capture: true, passive: true }
  window.addEventListener("keydown", (event) => (key = event.key), heard)
  window.addEventListener("pointerdown", () => (key = ""), heard)
}

/** The key the user pressed last, "" once a pointer was pressed after it. */
export const lastKey = () => key

/** Whether the last thing the user did was a key. */
export const byKeys = () => Boolean(key)
