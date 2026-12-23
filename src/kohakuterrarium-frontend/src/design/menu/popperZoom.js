/**
 * Drop-in `@popperjs/core` whose `createPopper` stays aligned under the
 * UI zoom preference (CSS `zoom` on `<html>`, see `platform/theme/theme.js`).
 *
 * Vite aliases `@popperjs/core` here, so every Element Plus popper
 * (dropdown, select, tooltip, popover, ...) is built by this module.
 */
import {
  applyStyles,
  arrow,
  computeStyles,
  eventListeners,
  flip,
  hide,
  offset,
  popperGenerator,
  popperOffsets,
  preventOverflow,
} from "@popperjs/core/dist/index.mjs"

export * from "@popperjs/core/dist/index.mjs"

const POSITION_KEYS = ["top", "right", "bottom", "left", "transform"]

export function scalePx(value, factor) {
  if (typeof value !== "string") return value
  return value.replace(/(-?\d*\.?\d+)px/g, (_, n) => `${Number(n) * factor}px`)
}

function popperZoom(state) {
  return state.elements.popper.currentCSSZoom || 1
}

function scaleBox(box, factor) {
  return {
    ...box,
    x: box.x * factor,
    y: box.y * factor,
    width: box.width * factor,
    height: box.height * factor,
  }
}

function scaleGeometry(state, factor) {
  state.rects = {
    reference: scaleBox(state.rects.reference, factor),
    popper: scaleBox(state.rects.popper, factor),
  }
  const offsets = state.modifiersData.popperOffsets
  if (offsets) state.modifiersData.popperOffsets = { x: offsets.x * factor, y: offsets.y * factor }
}

// The popper is sized from offsetWidth (CSS px) while the reference and
// boundaries come from getBoundingClientRect (zoomed px): align to zoomed.
// Once per update: a flip restarts the modifiers without re-measuring.
export const cssZoomRects = {
  name: "cssZoomRects",
  enabled: true,
  phase: "beforeRead",
  data: {},
  fn({ state, name }) {
    const zoom = popperZoom(state)
    if (zoom === 1 || state.modifiersData[name].scaled) return
    state.modifiersData[name].scaled = true
    const { width, height } = state.rects.popper
    state.rects.popper = { ...state.rects.popper, width: width * zoom, height: height * zoom }
  },
}

// The arrow modifier reads its own size and the popper's clientWidth in
// CSS px, so it runs between these two steps with geometry in CSS px.
export const cssZoomArrowEnter = {
  name: "cssZoomArrowEnter",
  enabled: true,
  phase: "main",
  requiresIfExists: ["offset", "flip", "preventOverflow"],
  fn({ state }) {
    const zoom = popperZoom(state)
    if (zoom !== 1) scaleGeometry(state, 1 / zoom)
  },
}

export const cssZoomArrowLeave = {
  name: "cssZoomArrowLeave",
  enabled: true,
  phase: "main",
  requires: ["cssZoomArrowEnter"],
  requiresIfExists: ["arrow"],
  fn({ state }) {
    const zoom = popperZoom(state)
    if (zoom !== 1) scaleGeometry(state, zoom)
  },
}

// Popper computes the popper position in zoomed px but writes CSS px,
// which the zoomed popper multiplies again: scale it back by the zoom.
export const cssZoom = {
  name: "cssZoom",
  enabled: true,
  phase: "beforeWrite",
  requires: ["computeStyles"],
  fn({ state }) {
    const zoom = popperZoom(state)
    if (zoom === 1 || !state.styles.popper) return
    const styles = { ...state.styles.popper }
    for (const key of POSITION_KEYS) styles[key] = scalePx(styles[key], 1 / zoom)
    state.styles.popper = styles
  },
}

export const createPopper = popperGenerator({
  defaultModifiers: [
    eventListeners,
    popperOffsets,
    computeStyles,
    applyStyles,
    offset,
    flip,
    preventOverflow,
    cssZoomArrowEnter,
    arrow,
    cssZoomArrowLeave,
    hide,
    cssZoomRects,
    cssZoom,
  ],
})
