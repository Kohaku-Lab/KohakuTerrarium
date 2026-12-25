/** The folders that the creatures of a session work in. */

import { fileKey } from "@/features/session/model/files/paths"
import { THIS_SERVER } from "@/features/session/model/files/filesAt"

/** The distinct ones, on every machine: `{ pwd, node, creature, creatures }`. */
export function workFolders(instance) {
  const folders = new Map()
  for (const creature of instance?.creatures || []) {
    const pwd = creature.pwd || instance.pwd || ""
    const node = creature.home_node || THIS_SERVER
    const key = fileKey(node, pwd)
    const folder = folders.get(key)
    if (folder) folder.creatures.push(creature.name)
    else folders.set(key, { pwd, node, creature: creature.name, creatures: [creature.name] })
  }
  return [...folders.values()]
}
