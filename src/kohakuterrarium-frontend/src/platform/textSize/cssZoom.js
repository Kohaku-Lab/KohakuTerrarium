/**
 * How many px on the screen one px of `el` is, by the zoom of its text and the scale of a canvas
 * it lies on: positions of the screen divided by it are its own.
 */
export function cssZoom(el) {
  const zoom = el?.currentCSSZoom || 1
  const shown = el?.offsetWidth ? el.getBoundingClientRect().width / (el.offsetWidth * zoom) : 1
  // `offsetWidth` is rounded, so a small difference is no scale.
  return Math.abs(shown - 1) > 0.01 ? zoom * shown : zoom
}
