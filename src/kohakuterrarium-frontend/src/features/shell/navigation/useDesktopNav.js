import { onBeforeUnmount } from "vue"

import { pruneTrail, stepTo } from "@/platform/navigation/stack"
import { usePageNav } from "@/features/shell/navigation/usePageNav"
import { goStudio, useStudioRoute } from "@/features/studio/app/useStudioRoute"
import { setAppMode, useAppMode } from "@/features/shell/rail/useAppMode"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { hasDesktopHost, onHostReady } from "@/platform/desktop/hostBridge"
import { inEditor } from "@/platform/desktop/vscode/editor"
import { setPages } from "@/platform/navigation/touchHistory"

const STUDIO = "in-studio:"

/**
 * Let the browser's Back and Forward move through the pages, sessions and places of Studio
 * in the order they were opened. Used by the desktop shell while it is on screen; the desktop
 * app and VS Code have no such buttons, and nothing is kept there.
 */
export function useDesktopNav() {
  if (inEditor() || hasDesktopHost()) return
  const tabs = useTabsStore()
  const { appMode } = useAppMode()
  const { route } = useStudioRoute()
  let ended = false
  // The tabs side by side on the screen, before the last change.
  let beside = []

  const isOpen = (id) => typeof id === "string" && (id.startsWith(STUDIO) || tabs.isOpen(id))

  function show(id) {
    if (id.startsWith(STUDIO)) {
      goStudio(JSON.parse(id.slice(STUDIO.length)))
      setAppMode("studio")
      return
    }
    setAppMode("terrarium")
    tabs.activateTab(id)
  }

  function next(pages, id) {
    const looked = beside.includes(id) && beside.includes(pages.at(-1))
    // A link that opened the page goes to its place only after the tabs of last time are there.
    const starts = pages.length === 1 && navigator.userActivation?.hasBeenActive === false
    beside = shownBeside()
    return stepTo(pruneTrail(pages, isOpen), id, looked || starts)
  }

  /** After a load the page of the entry is shown, also when another window left another one last. */
  function restore(saved, id) {
    const trail = pruneTrail(Array.isArray(saved) ? saved : [], isOpen)
    if (!trail.length) return next([], id)
    if (trail.at(-1) !== id) show(trail.at(-1))
    return next(trail, trail.at(-1))
  }

  const shownBeside = () =>
    appMode.value === "studio" ? [] : Object.values(tabs.tabGroups).map((group) => group.activeId)

  usePageNav({
    shown: () => {
      if (ended || !tabs.activeId) return null
      return appMode.value === "studio" ? STUDIO + JSON.stringify(route.value) : tabs.activeId
    },
    open: () => tabs.tabs.map((tab) => tab.id).join(","),
    restore,
    next,
    how: {
      show,
      visit: (pages, id) => stepTo(pages, id),
      onward: (saved) => pruneTrail(saved, isOpen),
    },
  })

  // The bridge of the pywebview shell comes only after the page.
  onBeforeUnmount(
    onHostReady(() => {
      ended = true
      setPages(null, null)
    }),
  )
}
