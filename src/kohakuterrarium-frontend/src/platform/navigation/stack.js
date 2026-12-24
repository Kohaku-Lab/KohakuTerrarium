/**
 * The pages behind the one a phone shows, as a list of tab ids from the Lab
 * up to the shown page. Pure functions; `useTouchNav` keeps them in step with
 * the browser's history.
 */

export const HOME = "dashboard"
const ROOTS = new Set(["settings", "catalog", "saved-sessions", "pearls", "stats", "graph"])

/** 0 the Lab, 1 the other main pages, 2 a session or editor, 3 a page about one session. */
export function pageLevel(id) {
  if (id === HOME) return 0
  if (ROOTS.has(id)) return 1
  return id.startsWith("inspect:") || id.startsWith("code-editor:") ? 3 : 2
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
