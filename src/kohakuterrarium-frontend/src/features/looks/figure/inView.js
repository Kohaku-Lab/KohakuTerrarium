/** Tells of each watched element whether it is on the screen, with one observer for all. */

const told = new WeakMap()
let observer = null

function tellAll(entries) {
  for (const entry of entries) told.get(entry.target)?.(entry.isIntersecting)
}

/** Call `tell(visible)` whenever `element` comes or goes, until the returned function is called. */
export function watchInView(element, tell) {
  if (typeof IntersectionObserver === "undefined") {
    tell(true)
    return () => {}
  }
  // A callback written here would keep the first element for good.
  observer ??= new IntersectionObserver(tellAll)
  told.set(element, tell)
  observer.observe(element)
  return () => {
    observer.unobserve(element)
    told.delete(element)
  }
}
