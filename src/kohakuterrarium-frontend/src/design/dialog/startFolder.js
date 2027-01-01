/** Where the folder dialog begins when its caller has no folder yet. */

import { projectsAPI } from "@/platform/api/api"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const KEY = "kt.chooser.last"
/** So many of the newest projects say where the user keeps them. */
const ASKED = 6

const nameOf = (purpose, node) => `${purpose}@${node || "_host"}`

/** The folder that holds `path`; "" for a disk. */
export function folderAbove(path) {
  const bare = path.replace(/[\\/]+$/, "")
  const cut = Math.max(bare.lastIndexOf("\\"), bare.lastIndexOf("/"))
  if (cut < 0) return ""
  const above = bare.slice(0, cut)
  return !above || /^[a-z]:$/i.test(above) ? bare.slice(0, cut + 1) : above
}

/** The last place for `purpose` on the machine `node`, in this browser. */
export const lastFolder = (purpose, node) => readLocalJsonPref(KEY, {})[nameOf(purpose, node)] || ""

export function keepLastFolder(purpose, node, folder) {
  if (!folder) return
  writeLocalJsonPref(KEY, { ...readLocalJsonPref(KEY, {}), [nameOf(purpose, node)]: folder })
}

/** The folder in which most of the newest projects of `node` lie, or "". */
export async function folderOfProjects(node) {
  const { projects } = await projectsAPI.list()
  const counts = new Map()
  const newest = projects
    .filter(
      (one) => one.path && one.exists !== false && (one.node || "_host") === (node || "_host"),
    )
    .sort((a, b) => (b.last_active || "").localeCompare(a.last_active || ""))
    .slice(0, ASKED)
  for (const { path } of newest) {
    const folder = folderAbove(path)
    if (folder) counts.set(folder, (counts.get(folder) || 0) + 1)
  }
  return [...counts].sort((a, b) => b[1] - a[1])[0]?.[0] || ""
}
