/**
 * The menu of a creature, a team or a part in Studio, for its "⋯" and a right click: `menu` is what
 * `ThingMenu` shows, null while it is closed.
 */

import { shallowRef } from "vue"

import { buttonMenuAnchor, contextMenuAnchor } from "@/design/menu/useFloatingMenu"
import { folderOf, teamFolderOf } from "@/features/studio/app/studioKinds"

/**
 * What a row of the open folder is to the menu: `{kind, name, title, path, config}` with the name of its
 * folder or file; `config` is what a conversation starts from, and a part has none.
 */
export const creatureThing = (row) => ({
  kind: "creatures",
  name: folderOf(row),
  title: row.name,
  path: row.path,
  config: row.ref || row.path,
})
export const teamThing = (row) => ({
  kind: "teams",
  name: teamFolderOf(row),
  title: row.name,
  path: row.path,
  config: row.ref || row.path,
})
export const partThing = (row) => ({
  kind: row.kind,
  name: row.name,
  title: row.name,
  path: row.path,
})

export function useThingMenu() {
  const menu = shallowRef(null)

  /** Open it below the button, or where the pointer is. */
  function open(event, thing) {
    event.preventDefault()
    const anchor = event.type === "contextmenu" ? contextMenuAnchor : buttonMenuAnchor
    menu.value = { thing, ...anchor(event) }
  }
  return { menu, open }
}
