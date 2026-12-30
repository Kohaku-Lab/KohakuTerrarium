const PASSIVE = { capture: true, passive: true }

/**
 * Marks the root with `data-finger` while a finger or a pen that touches the glass points at the page.
 *
 * A browser leaves `:hover` on what a finger touched last. Under the mark a `hover:` class holds
 * only as long as the finger presses (`uno.config.js`).
 */
export function installFingerPoints(view = window) {
  const root = view.document.documentElement
  const mark = (on) => root.toggleAttribute("data-finger", on)
  mark(view.matchMedia("(hover: none)").matches)
  view.addEventListener("pointerdown", (event) => mark(event.pointerType !== "mouse"), PASSIVE)
  view.addEventListener(
    "pointermove",
    ({ pointerType, buttons }) => {
      if (pointerType !== "touch" && !buttons) mark(false)
    },
    PASSIVE,
  )
}
