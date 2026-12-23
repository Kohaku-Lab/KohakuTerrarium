/**
 * Window events by which one part of the page asks another to open: the
 * command palette and the model configuration. Listen with
 * `onLayoutEvent(name, handler)`, ask with one of the helpers below.
 */

const target = typeof window !== "undefined" ? window : /** @type {any} */ ({})

export const LAYOUT_EVENTS = Object.freeze({
  PALETTE_OPEN: "palette:open",
  MODEL_CONFIG_OPEN: "model:config-open",
})

function _dispatch(name, detail) {
  if (typeof CustomEvent === "undefined" || !target.dispatchEvent) return
  target.dispatchEvent(new CustomEvent(name, { detail, cancelable: true }))
}

export function firePaletteOpen(detail = {}) {
  _dispatch(LAYOUT_EVENTS.PALETTE_OPEN, detail)
}

export function fireModelConfigOpen(detail = {}) {
  _dispatch(LAYOUT_EVENTS.MODEL_CONFIG_OPEN, detail)
}

export function onLayoutEvent(name, handler) {
  if (!target.addEventListener) return () => {}
  target.addEventListener(name, handler)
  return () => target.removeEventListener(name, handler)
}
