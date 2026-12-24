/**
 * What of a workspace can go into a package: its creatures, recipes and modules, each with
 * its `path` in the workspace and, for a module, the creatures that use it.
 */

import {
  CREATURE_ICON,
  TERRARIUM_ICON,
  kindMeta,
  workspaceModules,
} from "@/features/studio/app/studioKinds"

const folderOf = (path) =>
  String(path || "")
    .split(/[\\/]/)
    .filter(Boolean)
    .pop()

export function packageParts(summary) {
  const folders = (kind, icon, entries) =>
    (entries || []).map((entry) => ({
      path: `${kind}/${folderOf(entry.path)}`,
      name: entry.name,
      kind,
      icon,
      users: [],
    }))
  return [
    ...folders("creatures", CREATURE_ICON, summary?.creatures),
    ...folders("terrariums", TERRARIUM_ICON, summary?.terrariums),
    ...workspaceModules(summary).map((module) => ({
      path: module.path,
      name: module.name,
      kind: module.kind,
      icon: kindMeta(module.kind).icon,
      users: module.users || [],
    })),
  ]
}
