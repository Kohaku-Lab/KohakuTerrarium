/** The machines a session runs on, by their ids: the one of the server, then the workers. */

export const HOST_SITE = "_host"

/** Host first, then workers alphabetically. */
export function sortHosts(ids) {
  return [...ids].sort((a, b) => {
    if (a === b) return 0
    if (a === HOST_SITE) return -1
    if (b === HOST_SITE) return 1
    return a.localeCompare(b)
  })
}
