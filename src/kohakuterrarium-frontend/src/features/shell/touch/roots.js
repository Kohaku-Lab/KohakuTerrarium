/** The first page of Studio, which is an app of its own and no tab. */
export const STUDIO_ROOT = Object.freeze({
  id: "studio",
  label: "lab.rail.studio",
  icon: "i-carbon-tool-box",
})

/** The main pages of the touch shell, in the order of its bottom bar. */
export const ROOTS = Object.freeze([
  { id: "dashboard", kind: "dashboard", label: "lab.rail.lab", icon: "i-carbon-home" },
  {
    id: "saved-sessions",
    kind: "saved-sessions",
    label: "lab.history.title",
    icon: "i-carbon-recently-viewed",
  },
  { id: "pearls", kind: "pearls", label: "pearl.list.title", icon: "i-carbon-paint-brush" },
  { id: "catalog", kind: "catalog", label: "lab.library.title", icon: "i-carbon-catalog" },
  STUDIO_ROOT,
  { id: "settings", kind: "settings", label: "common.settings", icon: "i-carbon-settings" },
])

/** The main pages that list sessions: with two columns they stand on the left, beside the page that is open. */
export const LISTS = Object.freeze(["dashboard", "saved-sessions"])

/** The main page that lists what a tab of a kind shows. */
export const LISTED_IN = Object.freeze({ pearl: "pearls" })

/** The main page with tab id `id`, or null. */
export const rootOf = (id) => ROOTS.find((root) => root.id === id) || null
