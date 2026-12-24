/** Tells of each watched element whether it is on the screen, with one observer for all. */

const told = new WeakMap()
let observer = null

/** Call `tell(visible)` whenever `element` comes or goes, until the returned function is called. */
export function watchInView(element, tell) {
  if (typeof IntersectionObserver === "undefined") {
    tell(true)
    return () => {}
  }
  observer ??= new IntersectionObserver((entries) => {
    for (const entry of entries) told.get(entry.target)?.(entry.isIntersecting)
  })
  told.set(element, tell)
  observer.observe(element)
  return () => {
    observer.unobserve(element)
    told.delete(element)
  }
}
