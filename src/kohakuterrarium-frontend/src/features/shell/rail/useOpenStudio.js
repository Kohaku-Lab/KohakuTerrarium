/**
 * The shell's one way into Studio: switching apps, opening a workspace, the Studio surface
 * and rail navigator the shell shows in Studio mode, and keeping what a session has become,
 * loaded when first shown or asked for.
 */

import { setAppMode } from "@/features/shell/rail/useAppMode"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { goStudio, useStudioRoute } from "@/features/studio/app/useStudioRoute"
import { lazyView, loadPart } from "@/platform/pageVersion/lazyView"

export { goStudio, useStudioRoute }

export const StudioApp = lazyView(() => import("@/features/studio/app/StudioApp.vue"), {
  prefetch: false,
})
export const StudioRailNav = lazyView(
  () => import("@/features/studio/app/rail/StudioRailNav.vue"),
  { prefetch: false },
)

/** From a creature that runs to its files in Studio. */
export const StudioLink = lazyView(() => import("@/features/studio/app/StudioLink.vue"), {
  quiet: true,
})

const leaving = () => loadPart(() => import("@/features/studio/leaving/useLeaving"))

/** Keeping what a session has become: its team as a terrarium, or one of its creatures in Studio. */
export function useLeaving() {
  return {
    saveTeam: async (session) => (await leaving()).useLeaving().saveTeam(session),
    makeCreature: async (session, creature) =>
      (await leaving()).useLeaving().makeCreature(session, creature),
  }
}

/** Open `target` (a folder or "@") in Studio. */
export async function openWorkspace(target) {
  const { useStudioWorkspace } = await loadPart(
    () => import("@/features/studio/app/useStudioWorkspace"),
  )
  return useStudioWorkspace().openWorkspace(target)
}

/** The project folder and the name of a creature whose files are in `folder`; null for another place. */
export function placeIn({ folder }) {
  const [, workspace, name] = /^(.*?)[\\/]creatures[\\/]([^\\/]+)[\\/]?$/.exec(folder) || []
  return workspace ? { workspace, name } : null
}

/** Show a creature in Studio; resolves to whether its `workspace` could be opened. */
export async function openCreatureInStudio({ workspace, name }) {
  try {
    await openWorkspace(workspace)
  } catch {
    return false
  }
  goStudio({ view: "creature", name })
  setAppMode("studio")
  return true
}

/** Go to an app. Terrarium brings its home tab (the lab) forward; Studio is its own surface. */
export function useGoToApp() {
  const tabs = useTabsStore()
  return function goTo(mode) {
    setAppMode(mode)
    if (mode === "terrarium") tabs.openTab({ kind: "dashboard", id: "dashboard" })
  }
}
