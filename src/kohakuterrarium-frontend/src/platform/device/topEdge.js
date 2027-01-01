/**
 * The colour that an iPhone gives the line of its clock (`.kt-top-edge` in style.css).
 *
 * Safari takes it from the element at the top edge, and looks again only when an element with
 * a fixed place comes or goes: for another colour the element is put in anew.
 */

const EDGE = ".kt-top-edge"
const covers = new Set()
let painted = null

const levelOf = (el) => Number(getComputedStyle(el).zIndex) || 0

/** Give the top edge the colour of the topmost cover, or without one that of the top bar. */
export function paintTopEdge() {
  const edge = document.querySelector(EDGE)
  if (!edge) return
  const top = [...covers].sort((a, b) => levelOf(a) - levelOf(b)).at(-1)
  const own = top ? getComputedStyle(top).backgroundColor : ""
  const color = own || getComputedStyle(document.documentElement).getPropertyValue("--v2-chrome")
  if (color === painted) return
  painted = color
  const next = edge.cloneNode()
  next.style.backgroundColor = own
  edge.replaceWith(next)
}

/** `el` covers the top of the page with a colour of its own. Returns the function that ends it. */
export function coverTopEdge(el) {
  covers.add(el)
  paintTopEdge()
  return () => {
    covers.delete(el)
    paintTopEdge()
  }
}
