/**
 * The menu of a creature, a team or a part in Studio, for its "⋯" and a right click: `menu` is what
 * `ThingMenu` shows, null while it is closed. `has` is whether there is anything in it for this user.
 */

import { computed, shallowRef } from "vue"

import { buttonMenuAnchor, contextMenuAnchor } from "@/design/menu/useFloatingMenu"
import { isInstalled } from "@/features/studio/app/ownProject"
import { folderOf, teamFolderOf } from "@/features/studio/app/studioKinds"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"

/** What a row of the open folder is to the menu: `{kind, name, title}`. */
export const creatureThing = (row) => ({ kind: "creatures", name: folderOf(row), title: row.name })
export const teamThing = (row) => ({ kind: "teams", name: teamFolderOf(row), title: row.name })
export const partThing = (row) => ({ kind: row.kind, name: row.name, title: row.name })

export function useThingMenu() {
  const ws = useStudioWorkspaceStore()
  const menu = shallowRef(null)
  const has = computed(() => ws.summary?.writable !== false || isInstalled(ws))

  /** Open it below the button, or where the pointer is. */
  function open(event, thing) {
    if (!has.value) return
    event.preventDefault()
    const anchor = event.type === "contextmenu" ? contextMenuAnchor : buttonMenuAnchor
    menu.value = { thing, ...anchor(event) }
  }
  return { menu, has, open }
}
