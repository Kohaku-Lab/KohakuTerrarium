/** What the menu of a creature, a team or a part in Studio does besides deleting it; each says itself how it went. */

import { ElMessage } from "element-plus"

import { askName } from "@/design/dialog/askName"
import { copyTexts } from "@/features/catalog/packageCopy"
import { creatureAPI, moduleAPI, raiseAPI } from "@/features/studio/store/api"
import { useStudioWorkspaceStore } from "@/features/studio/store/workspace"
import { PROJECT_REF, goStudio, rememberWorkspace } from "@/state/tabs/useStudioRoute"

const VIEWS = { creatures: "creature", teams: "team" }

export function openThing({ kind, name }) {
  goStudio(VIEWS[kind] ? { view: VIEWS[kind], name } : { view: "module", kind, name })
}

/** Copy it into the user's own project, and open the copy there. */
export async function copyThing(t, thing) {
  const ws = useStudioWorkspaceStore()
  const isOwn = ws.summary?.is_project
  const { done } = copyTexts(ws.summary?.package)
  try {
    const made =
      thing.kind === "creatures"
        ? await creatureAPI.copy(thing.name)
        : await moduleAPI.copy(thing.kind, thing.name)
    if (isOwn) await ws.refresh()
    else {
      await ws.open(PROJECT_REF)
      rememberWorkspace(PROJECT_REF)
    }
    openThing({ kind: thing.kind, name: made.name })
    const said = isOwn ? "studioApp.menu.copied" : done
    ElMessage.success(t(said, { name: made.name, of: thing.title }))
  } catch (err) {
    ElMessage.error(err?.message || String(err))
  }
}

/** Ask for another name and give it to a creature or team; whether it has another one now. */
export async function renameThing(t, { kind, name, title }) {
  const to = await askName(t, title, t("studioApp.menu.newName", { name: title }))
  if (!to) return false
  try {
    await raiseAPI.rename(kind === "teams" ? { of: "teams", name } : name, to)
  } catch (err) {
    ElMessage.error(err?.message || String(err))
    return false
  }
  void useStudioWorkspaceStore()
    .refresh()
    .catch(() => {})
  return true
}
