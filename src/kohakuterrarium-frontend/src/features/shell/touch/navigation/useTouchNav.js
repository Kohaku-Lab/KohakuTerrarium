import { prunePages, restorePages, visitPage } from "@/platform/navigation/stack"
import { isStudioPage, showStudioPage, studioPage } from "@/features/shell/navigation/studioPages"
import { usePageNav } from "@/features/shell/navigation/usePageNav"
import { setAppMode, useAppMode } from "@/features/shell/rail/useAppMode"
import { useStudioRoute } from "@/features/shell/rail/useOpenStudio"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { parseTabId } from "@/features/shell/tabs/store/tabsUrl"
import { useShellKind } from "@/platform/device/useShellKind"

/**
 * Let the browser's Back move between a phone's pages: from a session to where
 * it was opened, and from there to the Lab; on a tablet also out of Studio. Used by the phone shell while it is
 * on screen; the tabs store stays the source of what is shown.
 */
export function useTouchNav() {
  const tabs = useTabsStore()
  const { hasStudio } = useShellKind()
  const { inStudio } = useAppMode()
  const { route } = useStudioRoute()
  const isOpen = (id) => (isStudioPage(id) ? hasStudio.value : tabs.isOpen(id))

  function show(id) {
    if (isStudioPage(id)) return showStudioPage(id)
    setAppMode("terrarium")
    if (tabs.activeId === id) return
    if (isOpen(id)) tabs.activateTab(id)
    else tabs.openTab(parseTabId(id))
  }

  usePageNav({
    shown: () => (inStudio.value ? studioPage(route.value) : tabs.activeId),
    open: () => [hasStudio.value, ...tabs.tabs.map((tab) => tab.id)].join(","),
    restore: (saved, id) => restorePages(saved, id, isOpen),
    next: (pages, id) => visitPage(prunePages(pages, isOpen), id),
    how: { show, visit: visitPage },
  })
}
