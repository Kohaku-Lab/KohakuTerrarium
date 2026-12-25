/**
 * The shell's one way into Studio: switching apps, opening a workspace, and the Studio surface
 * and rail navigator the shell shows in Studio mode, loaded when first shown.
 */

import { setAppMode } from "@/features/shell/rail/useAppMode"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { lazyView } from "@/platform/pageVersion/lazyView"

export { default as StudioLink } from "@/features/studio/app/StudioLink.vue"
export { goStudio, useStudioRoute } from "@/features/studio/app/useStudioRoute"
export { useStudioWorkspace } from "@/features/studio/app/useStudioWorkspace"
export { useLeaving } from "@/features/studio/raise/useLeaving"

export const StudioApp = lazyView(() => import("@/features/studio/app/StudioApp.vue"), {
  prefetch: false,
})
export const StudioRailNav = lazyView(
  () => import("@/features/studio/app/rail/StudioRailNav.vue"),
  { prefetch: false },
)

/** Go to an app. Terrarium brings its home tab (the lab) forward; Studio is its own surface. */
export function useGoToApp() {
  const tabs = useTabsStore()
  return function goTo(mode) {
    setAppMode(mode)
    if (mode === "terrarium") tabs.openTab({ kind: "dashboard", id: "dashboard" })
  }
}
