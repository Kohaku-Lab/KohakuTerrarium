/** Give the canvas around `el` the keys again, before `el` goes away and takes them with it. */
export function toCanvas(el) {
  const canvas = el.closest(".kt-graph-surface")?.querySelector(".kt-graph-canvas, .kt-bus")
  canvas?.focus({ preventScroll: true })
}
