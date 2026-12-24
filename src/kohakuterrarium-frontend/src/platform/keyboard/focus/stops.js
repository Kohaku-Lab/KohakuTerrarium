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
let pressed = null
function press({ target }) {
  pressed = target.closest?.(STOPS) || null
}
if (typeof window !== "undefined") {
  const heard = { capture: true, passive: true }
  window.addEventListener("keydown", (event) => (key = event.key), heard)
  window.addEventListener("pointerdown", (event) => ((key = ""), press(event)), heard)
  // What a screen reader activates is a click without a pointer.
  window.addEventListener("click", press, heard)
}

/** The key the user pressed last, "" once a pointer was pressed after it. */
export const lastKey = () => key

/** Whether the last thing the user did was a key. */
export const byKeys = () => Boolean(key)

/** The control that was tapped, clicked or activated last, or null. */
export const lastPressed = () => pressed

/** What a new layer was opened from while `at` has the focus: a tap leaves the focus where it was, on some systems nowhere. */
export function openedFrom(at) {
  const tapped = !byKeys() && !isTextField(at) && lastPressed()
  return tapped && tapped.isConnected ? tapped : at
}

/** Focus the part `el` as a whole. */
export function focusWhole(el) {
  if (!el.hasAttribute("tabindex")) el.tabIndex = -1
  el.focus({ preventScroll: true })
}

/** How long after a layer closed its opener may still come into view, or go away. */
const SETTLES_MS = 1000

/** Focus `el` again, also one that is drawn only later; when it goes away, a tap leaves the focus to the page. */
export function giveBack(el) {
  const until = performance.now() + SETTLES_MS
  el.focus({ preventScroll: true })
  const look = () => {
    const at = document.activeElement
    if (at && at !== document.body && at !== el) return
    if (el.isConnected) {
      if (at !== el) el.focus({ preventScroll: true })
    } else {
      const main = !byKeys() && [...document.querySelectorAll('main, [role="main"]')].find(isShown)
      return void (main && focusWhole(main))
    }
    if (performance.now() < until) requestAnimationFrame(look)
  }
  requestAnimationFrame(look)
}
