import { prunePages, restorePages, visitPage } from "@/platform/navigation/stack"
import { usePageNav } from "@/features/shell/navigation/usePageNav"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { parseTabId } from "@/features/shell/tabs/store/tabsUrl"

/**
 * Let the browser's Back move between a phone's pages: from a session to where
 * it was opened, and from there to the Lab. Used by the phone shell while it is
 * on screen; the tabs store stays the source of what is shown.
 */
export function useTouchNav() {
  const tabs = useTabsStore()
  const isOpen = (id) => tabs.isOpen(id)

  function show(id) {
    if (tabs.activeId === id) return
    if (isOpen(id)) tabs.activateTab(id)
    else tabs.openTab(parseTabId(id))
  }

  usePageNav({
    shown: () => tabs.activeId,
    open: () => tabs.tabs.map((tab) => tab.id).join(","),
    restore: (saved, id) => restorePages(saved, id, isOpen),
    next: (pages, id) => visitPage(prunePages(pages, isOpen), id),
    how: { show, visit: visitPage },
  })
}
