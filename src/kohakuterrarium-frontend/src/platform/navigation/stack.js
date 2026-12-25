/**
 * The pages behind the one that is shown, as a list of ids. On a phone they lead from
 * the Lab up to the shown page (`visitPage`, `prunePages`, `restorePages`); on the
 * desktop they are the trail of what was opened, in that order (`stepTo`, `pruneTrail`).
 * Pure functions; `usePageNav` keeps them in step with the browser's history.
 */

export const HOME = "dashboard"
/** Before the route of a page of Studio, as its id. */
export const STUDIO = "in-studio:"
const ROOTS = new Set([
  "settings",
  "catalog",
  "saved-sessions",
  "pearls",
  "waiting",
  "stats",
  "graph",
  `${STUDIO}{"view":"overview"}`,
])

/** 0 the Lab, 1 the other main pages, 2 a session, an editor or a page in Studio, 3 a page about one session or of one pearl. */
export function pageLevel(id) {
  if (id === HOME) return 0
  if (ROOTS.has(id)) return 1
  return ["inspect:", "code-editor:", "pearl:"].some((kind) => id.startsWith(kind)) ? 3 : 2
}

/** Show `id`: go back to it when it is behind, else put it over the pages above which it belongs. */
export function visitPage(pages, id) {
  const at = pages.indexOf(id)
  if (at >= 0) return pages.slice(0, at + 1)
  const level = pageLevel(id)
  const below = pages.filter((page) => page !== HOME && pageLevel(page) < level)
  return level === 0 ? [HOME] : [HOME, ...below, id]
}

/** Drop pages that were closed; the Lab always stays. */
export function prunePages(pages, isOpen) {
  return pages.filter((id) => id === HOME || isOpen(id))
}

/** Rebuild the pages after a reload from those `saved` with the history entry. */
export function restorePages(saved, active, isOpen) {
  const known = Array.isArray(saved) ? saved.filter((id) => typeof id === "string") : []
  return visitPage(prunePages([HOME, ...known.filter((id) => id !== HOME)], isOpen), active)
}

/** Drop closed pages from a trail, and the step between two that are the same without them. */
export function pruneTrail(trail, isOpen) {
  return trail.filter(isOpen).filter((id, at, rest) => id !== rest[at - 1])
}

/** Put `id` at the end of a trail; `instead` of the last page when both were on the screen. */
export function stepTo(trail, id, instead = false) {
  return pruneTrail([...(instead ? trail.slice(0, -1) : trail), id], () => true)
}
