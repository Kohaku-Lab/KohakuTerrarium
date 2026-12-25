/** The files of a turn for the card at its end. Pure functions. */

import { pathKey } from "@/features/session/model/files/paths"
import { turnPaths } from "@/features/session/touch/files/changes"

const NONE = { added: 0, removed: 0 }

/**
 * `{path, items, counts}` of every file that the turn ending at `index` changed, last
 * written first: those of `kept`, whose changes are known, and those that its calls only
 * name, as in sessions from before changes were kept. `base` is where the creature works.
 */
export function turnFiles(messages, index, kept, base) {
  // Without a folder, a file is known by the end of its path.
  const isOf = (path) => (file) =>
    pathKey(file.path) === pathKey(path) ||
    (!base && file.path.toLowerCase().endsWith(`/${path.toLowerCase()}`))
  const files = new Map()
  for (const path of turnPaths(messages, index, base)) {
    const file = kept.find(isOf(path)) || { path, items: [], counts: NONE }
    files.set(pathKey(file.path), file)
  }
  for (const file of kept) if (!files.has(pathKey(file.path))) files.set(pathKey(file.path), file)
  return [...files.values()]
}
