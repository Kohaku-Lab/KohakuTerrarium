/**
 * How many px on the screen one px of `el` is, by the zoom of its text and the scale of a canvas
 * it lies on: positions of the screen divided by it are its own.
 */
export function cssZoom(el) {
  const zoom = el?.currentCSSZoom || 1
  const shown = el?.offsetWidth ? el.getBoundingClientRect().width / (el.offsetWidth * zoom) : 1
  // `offsetWidth` is rounded, so a small difference is no scale.
  if (Math.abs(shown - 1) <= 0.01) return zoom
  return el.getBoundingClientRect().width / exactWidth(el)
}

/** `offsetWidth` with its fraction: a row far above the view is thousands of px away. */
function exactWidth(el) {
  const style = getComputedStyle(el)
  const around = ["paddingLeft", "paddingRight", "borderLeftWidth", "borderRightWidth"]
  const more = style.boxSizing === "border-box" ? [] : around.map((side) => parseFloat(style[side]))
  const width = more.reduce((sum, px) => sum + (px || 0), parseFloat(style.width))
  return Math.abs(width - el.offsetWidth) < 1 ? width : el.offsetWidth
}

/** Scroll `el` by so many px of its own, to the nearest place it can have: WebKit cuts the fraction off. */
export function moveView(el, by) {
  const to = el.scrollTop + by
  el.scrollTop = to
  if (to - el.scrollTop > 0.5) el.scrollTop = to + 0.5
}
